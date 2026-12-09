"""Profil normal (sain) d'une machine : normalisation robuste des indicateurs.

Appris uniquement sur la période saine (``train``). Deux étapes :

1. **Résidus de contexte** : les niveaux de vibration et de température dépendent de la
   charge (vue par le courant) et, pour la température, de l'ambiante (cycle jour/nuit).
   Une régression linéaire apprise sur la période saine prédit ces niveaux ; on garde le
   **résidu**, qui ne bouge que si la machine change de comportement.
2. **Scores z robustes** : ``(x - médiane) / (1,4826 × MAD)`` par indicateur.

Les indicateurs manquants (capteur figé ou déconnecté : valeurs retirées au nettoyage)
restent NaN et sont comptés : au-delà de ``max_missing_fraction``, la fenêtre n'est pas
évaluée. Masquer aussi les capteurs en cours de correction de dérive a été testé : cela
cache la vraie surchauffe d'une machine dont le capteur dérive (détection 98 % → 90 %).
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

from ml.features.windows import feature_names

RESIDUAL_TARGETS: tuple[str, ...] = (
    "temperature_c_mean",
    "vibration_rms_mean",
    "vib_1x_mean",
    "vib_hf_mean",
)
RESIDUAL_INPUTS: tuple[str, ...] = ("current_a_mean", "hour_sin", "hour_cos")
Z_CLIP = 20.0


@dataclass
class HealthyProfile:
    """Normalisation apprise sur la période saine d'une machine."""

    features: list[str] = field(default_factory=feature_names)
    max_missing_fraction: float = 0.3
    coefs: dict[str, np.ndarray] = field(default_factory=dict)
    center: pd.Series | None = None
    scale: pd.Series | None = None

    def _design(self, frame: pd.DataFrame) -> np.ndarray:
        return np.column_stack([np.ones(len(frame))] + [frame[c] for c in RESIDUAL_INPUTS])

    def _with_residuals(self, frame: pd.DataFrame) -> pd.DataFrame:
        out = frame[self.features].copy()
        x = self._design(frame)
        for target, coef in self.coefs.items():
            out[target] = frame[target] - x @ coef
        return out

    def fit(self, train: pd.DataFrame) -> HealthyProfile:
        """Apprend régressions de contexte, médianes et dispersions."""
        complete = train.dropna(subset=list(RESIDUAL_TARGETS) + list(RESIDUAL_INPUTS))
        x = self._design(complete)
        for target in RESIDUAL_TARGETS:
            coef, *_ = np.linalg.lstsq(x, complete[target].to_numpy(), rcond=None)
            self.coefs[target] = coef
        values = self._with_residuals(train)
        self.center = values.median()
        mad = (values - self.center).abs().median() * 1.4826
        floor = 1e-3 * values.abs().median().clip(lower=1e-6) + 1e-9
        self.scale = mad.where(mad > floor, floor)
        return self

    def transform(self, frame: pd.DataFrame) -> tuple[pd.DataFrame, np.ndarray]:
        """Scores z (NaN conservés = indicateur non mesuré) et booléen « fenêtre évaluable ».

        Chaque détecteur gère lui-même les NaN : un indicateur manquant ne doit pas
        ressembler à une valeur « normale » pour un modèle qui apprend des corrélations.
        """
        assert self.center is not None and self.scale is not None, "profil non appris"
        z = (self._with_residuals(frame) - self.center) / self.scale
        missing = z.isna().mean(axis=1).to_numpy()
        return z.clip(-Z_CLIP, Z_CLIP), missing <= self.max_missing_fraction
