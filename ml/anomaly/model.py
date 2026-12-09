"""Modèle d'anomalie complet d'une machine : profil sain + détecteur + logique d'alerte.

C'est l'objet versionné dans MLflow et chargé par le scorer. Il contient aussi la
lecture « zéro » de référence (dérive de calibration) apprise sur la période saine.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from ml.anomaly.alarm import AlarmPolicy, Calibration, apply_policy, calibrate
from ml.anomaly.detectors import Detector, make_detector
from ml.anomaly.profile import HealthyProfile

TOP_K = 3


@dataclass
class AnomalyModel:
    """Profil sain, détecteur et seuils d'une machine."""

    machine_id: str
    detector_name: str
    policy: AlarmPolicy
    seed: int = 0
    profile: HealthyProfile = field(default_factory=HealthyProfile)
    detector: Detector | None = None
    calibration: Calibration | None = None
    drift_reference: dict[str, float] = field(default_factory=dict)
    trained_on: dict[str, str] = field(default_factory=dict)

    def fit(self, train: pd.DataFrame, calib: pd.DataFrame) -> AnomalyModel:
        """Apprend le profil et le détecteur sur ``train``, les seuils sur ``calib``."""
        self.profile = HealthyProfile().fit(train)
        z_train, ok = self.profile.transform(train)
        self.detector = make_detector(self.detector_name, self.seed).fit(z_train[ok])
        self.calibration = calibrate(self._raw_scores(calib), self.policy)
        self.trained_on = {
            "train_start": str(train.index.min()),
            "train_end": str(train.index.max()),
            "calibration_end": str(calib.index.max()),
            "train_windows": str(len(train)),
        }
        return self

    def _raw_scores(self, frame: pd.DataFrame) -> np.ndarray:
        assert self.detector is not None, "modèle non entraîné"
        z, ok = self.profile.transform(frame)
        scores = self.detector.score(z)
        return np.where(ok, scores, np.nan)

    def score(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Score, alerte, sévérité et principaux contributeurs de chaque fenêtre."""
        assert self.detector is not None and self.calibration is not None
        z, ok = self.profile.transform(frame)
        raw = np.where(ok, self.detector.score(z), np.nan)
        result = apply_policy(raw, self.calibration, self.policy)
        result.index = frame.index
        result["threshold"] = self.calibration.threshold
        contrib = self.detector.contributions(z)
        result["top_contributors"] = [
            top_contributors(contrib.iloc[i], z.iloc[i]) for i in range(len(z))
        ]
        return result

    def summary(self) -> dict[str, Any]:
        """Métadonnées lisibles (paramètres MLflow)."""
        assert self.detector is not None and self.calibration is not None
        return {
            "machine_id": self.machine_id,
            "detector": self.detector_name,
            "seed": self.seed,
            **{f"policy.{k}": v for k, v in self.policy.to_dict().items()},
            **{f"detector.{k}": v for k, v in self.detector.params().items()},
            "threshold": round(self.calibration.threshold, 4),
            "drift_reference": json.dumps(self.drift_reference),
            **self.trained_on,
        }


def top_contributors(contrib: pd.Series, z: pd.Series, k: int = TOP_K) -> list[dict[str, Any]]:
    """Les ``k`` indicateurs qui pèsent le plus, avec leur part et leur score z."""
    total = float(contrib.sum()) or 1.0
    best = contrib.sort_values(ascending=False).head(k)
    return [
        {
            "feature": name,
            "share": round(float(value) / total, 3),
            "z": None if pd.isna(z[name]) else round(float(z[name]), 2),
        }
        for name, value in best.items()
    ]
