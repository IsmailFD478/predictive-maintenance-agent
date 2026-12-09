"""Indicateurs par fenêtre glissante, calculés sur la série nettoyée d'une machine.

- **Fenêtre de 60 min, pas de 10 min** : un score toutes les 10 minutes. Une fenêtre de
  10 min (10 points) rend kurtosis et facteur de crête trop bruités pour être utiles.
- **Régime établi uniquement** : la fenêtre doit être entièrement en marche et commencer au
  moins ``warmup_minutes`` après le démarrage (la température met ~1 h à se stabiliser).
  Comparer arrêt et marche, ou un démarrage à froid à un régime chaud, produirait de
  fausses alertes.
- **Pas de FFT** : avec une mesure par minute, elle n'aurait pas de sens physique ; les bandes
  ``vib_1x`` / ``vib_hf`` du capteur vibratoire jouent ce rôle.

Chaque fenêtre porte aussi un diagnostic de **qualité de données** (``dq_issue``) issu des
codes du prétraitement (capteur figé, dérive de calibration, trous longs) : un défaut de
capteur doit produire une alerte « qualité de données », pas « la machine se dégrade ».
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from preprocessing.clean import DRIFT, MISSING, OUT_OF_BOUNDS, STUCK

LEVEL_SENSORS: tuple[str, ...] = (
    "vibration_rms",
    "vib_1x",
    "vib_hf",
    "temperature_c",
    "current_a",
    "rpm",
)
DQ_SENSORS: tuple[str, ...] = ("vibration_rms", "temperature_c", "current_a", "rpm")
CONTEXT_COLUMNS: tuple[str, ...] = ("hour_sin", "hour_cos")


@dataclass(frozen=True)
class WindowConfig:
    """Paramètres des fenêtres (en minutes, pour une période de 60 s)."""

    length_min: int = 60
    step_min: int = 10
    warmup_minutes: int = 60  # 120 min testé : trop peu de fenêtres saines, plus de fausses alertes
    min_valid_fraction: float = 0.75  # points valides requis par capteur
    dq_fraction: float = 0.5  # part de la fenêtre au-delà de laquelle un défaut capteur compte


def feature_names() -> list[str]:
    """Liste ordonnée des indicateurs produits (hors contexte et qualité)."""
    names = [f"{s}_{stat}" for s in LEVEL_SENSORS for stat in ("mean", "std")]
    names += [
        "vibration_rms_peak",
        "vibration_rms_crest",
        "vibration_rms_kurt",
        "vibration_rms_skew",
        "vib_hf_kurt",
        "hf_ratio",
    ]
    return names


def _minutes_since_start(rpm: np.ndarray) -> np.ndarray:
    """Minutes écoulées depuis le dernier démarrage (0 à l'arrêt ou si inconnu)."""
    running = np.nan_to_num(rpm, nan=0.0) > 0
    out = np.zeros(len(rpm))
    count = 0.0
    for i, r in enumerate(running):
        count = count + 1 if r else 0.0
        out[i] = count
    return out


def compute_window_features(cleaned: pd.DataFrame, cfg: WindowConfig | None = None) -> pd.DataFrame:
    """Indicateurs des fenêtres en régime établi.

    Args:
        cleaned: sortie de ``preprocessing.clean.clean_machine`` (grille régulière d'1 min,
            colonnes ``<capteur>``, ``<capteur>_flag``).

    Returns:
        DataFrame indexé par la **fin** de fenêtre : indicateurs, contexte (heure),
        ``n_valid`` et ``dq_issue`` (ex. ``"vibration_rms:stuck"``, chaîne vide si aucun).
    """
    cfg = cfg or WindowConfig()
    n = cfg.length_min
    min_points = int(np.ceil(cfg.min_valid_fraction * n))
    df = cleaned
    out = pd.DataFrame(index=df.index)

    for s in LEVEL_SENSORS:
        x = df[s]
        roll = x.rolling(n, min_periods=min_points)
        out[f"{s}_mean"] = roll.mean()
        out[f"{s}_std"] = roll.std()
    vib = df["vibration_rms"].rolling(n, min_periods=min_points)
    rms = np.sqrt((df["vibration_rms"] ** 2).rolling(n, min_periods=min_points).mean())
    out["vibration_rms_peak"] = vib.max()
    out["vibration_rms_crest"] = out["vibration_rms_peak"] / rms
    out["vibration_rms_kurt"] = vib.kurt()
    out["vibration_rms_skew"] = vib.skew()
    out["vib_hf_kurt"] = df["vib_hf"].rolling(n, min_periods=min_points).kurt()
    out["hf_ratio"] = out["vib_hf_mean"] / out["vib_1x_mean"]

    hours = np.asarray(df.index.hour + df.index.minute / 60.0, dtype=float)
    out["hour_sin"] = np.sin(2 * np.pi * hours / 24)
    out["hour_cos"] = np.cos(2 * np.pi * hours / 24)

    # Validité : fenêtre entièrement en régime établi
    since_start = _minutes_since_start(df["rpm"].to_numpy(dtype=float))
    steady = since_start >= n + cfg.warmup_minutes
    out["n_valid"] = df["vibration_rms"].notna().rolling(n).sum()

    # Qualité de données par capteur sur la fenêtre
    issues = pd.Series("", index=df.index, dtype=object)
    for s in DQ_SENSORS:
        flags = df[f"{s}_flag"]
        stuck = (flags == STUCK).rolling(n).mean()
        drift = (flags == DRIFT).rolling(n).mean()
        lost = flags.isin([MISSING, OUT_OF_BOUNDS]) & df[s].isna()  # trou non comblé
        lost_frac = lost.rolling(n).mean()
        for label, frac in (("stuck", stuck), ("calib_drift", drift), ("missing", lost_frac)):
            hit = (frac >= cfg.dq_fraction).to_numpy()
            issues[hit] = issues[hit].where(issues[hit] == "", issues[hit] + ";") + f"{s}:{label}"

    out["dq_issue"] = issues
    # une fenêtre tous les ``step_min`` (fins de fenêtre alignées sur la grille)
    on_step = (df.index.minute % cfg.step_min) == (cfg.step_min - 1)
    keep = steady & on_step
    out = out[keep]
    out.index.name = "time"
    return out
