"""Jeux de données d'évaluation : génération → ingestion → nettoyage → indicateurs + vérité.

Chaque graine donne un historique complet du parc passé par **la même chaîne** qu'en
production (règles d'ingestion, prétraitement, indicateurs), sans MQTT pour aller vite.
Les résultats sont mis en cache dans ``data/processed/anomaly_datasets/``.

Découpage temporel par machine (en jours depuis le début de l'historique) :

- ``train``       : [0, 14[  — profil sain ;
- ``calibration`` : [14, 21[ — seuils d'alerte ;
- ``test``        : [21, fin].

Les scénarios de ``fleet.yaml`` placent toutes les dérives après le jour 25 ; une machine
dont la dérive commencerait plus tôt est signalée (``onset_in_reference``).
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from common.config import FleetConfig
from ml.features.windows import WindowConfig, compute_window_features
from preprocessing.clean import clean_machine
from preprocessing.evaluate import offline_ingestion
from simulator.generate import generate_fleet

log = logging.getLogger(__name__)

TRAIN_DAYS = 14.0
CALIBRATION_DAYS = 7.0
DEFAULT_END = pd.Timestamp("2026-12-01 00:00", tz="UTC")
CACHE_DIR = Path("data/processed/anomaly_datasets")


@dataclass
class MachineData:
    """Indicateurs d'une machine et vérité terrain associée."""

    machine_id: str
    features: pd.DataFrame  # indicateurs + colonnes 'split', 'h' (santé moyenne de la fenêtre)
    failure_time: pd.Timestamp | None
    drift_onset: pd.Timestamp | None
    sensor_fault: dict | None
    start: pd.Timestamp


def split_labels(index: pd.DatetimeIndex, start: pd.Timestamp) -> np.ndarray:
    """Étiquette train / calibration / test de chaque fenêtre."""
    days = np.asarray((index - start) / pd.Timedelta(days=1), dtype=float)
    return np.where(
        days < TRAIN_DAYS,
        "train",
        np.where(days < TRAIN_DAYS + CALIBRATION_DAYS, "calibration", "test"),
    )


def build_dataset(
    fleet: FleetConfig,
    seed: int,
    *,
    end: pd.Timestamp = DEFAULT_END,
    days: float = 60.0,
    window: WindowConfig | None = None,
    cache: bool = True,
) -> dict[str, MachineData]:
    """Construit (ou relit du cache) le jeu d'une graine."""
    window = window or WindowConfig()
    key = f"w{window.length_min}s{window.step_min}u{window.warmup_minutes}"
    path = CACHE_DIR / f"seed{seed}_end{end:%Y%m%d}_d{days:g}_{key}.parquet"
    run = generate_fleet(fleet, seed, end=end, days=days)
    metas = {m["machine_id"]: m for m in run.machines_meta}

    if cache and path.exists():
        frame = pd.read_parquet(path)
    else:
        assert run.messages is not None
        accepted, oob, _ = offline_ingestion(run.messages, fleet)
        parts = []
        for machine_id, meta in metas.items():
            truth = run.clean[run.clean["machine_id"] == machine_id].set_index("time")
            m_oob = None
            if not oob.empty:
                m_oob = (
                    oob[oob["machine_id"] == machine_id]
                    .drop(columns="machine_id")
                    .groupby("time")
                    .any()
                )
            cleaned = clean_machine(
                accepted[accepted["machine_id"] == machine_id].drop(columns="machine_id"),
                meta["nominal"],
                out_of_bounds=m_oob,
                grid=pd.DatetimeIndex(truth.index),
            ).data
            feats = compute_window_features(cleaned, window)
            h = truth["health_index"].rolling(window.length_min, min_periods=1).mean()
            feats["h"] = h.reindex(feats.index).to_numpy()
            feats["machine_id"] = machine_id
            parts.append(feats.reset_index())
        frame = pd.concat(parts, ignore_index=True)
        if cache:
            path.parent.mkdir(parents=True, exist_ok=True)
            frame.to_parquet(path, index=False)

    start = run.clean["time"].min()
    out: dict[str, MachineData] = {}
    for machine_id, meta in metas.items():
        feats = frame[frame["machine_id"] == machine_id].drop(columns="machine_id")
        feats = feats.set_index("time")
        feats["split"] = split_labels(pd.DatetimeIndex(feats.index), start)
        onset = pd.Timestamp(meta["drift_onset"]) if meta["drift_onset"] else None
        if onset is not None and onset < start + pd.Timedelta(days=TRAIN_DAYS + CALIBRATION_DAYS):
            log.warning("%s : dérive dans la période de référence (graine %d)", machine_id, seed)
        out[machine_id] = MachineData(
            machine_id=machine_id,
            features=feats,
            failure_time=pd.Timestamp(meta["failure_time"]) if meta["failure_time"] else None,
            drift_onset=onset,
            sensor_fault=meta["sensor_fault"],
            start=start,
        )
    return out
