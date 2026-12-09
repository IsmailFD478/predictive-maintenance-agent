"""Logique d'alerte : du score brut à l'alerte, avec les garde-fous contre les fausses alertes.

1. **Normalisation** : score ramené à l'échelle de la période de calibration
   (``(s - médiane) / MAD``), comparable d'une machine et d'un détecteur à l'autre.
2. **Lissage** (au choix) :
   - ``none``  : score instantané ;
   - ``ewma``  : moyenne mobile exponentielle — suit une dérive lente et efface le bruit ;
   - ``cusum`` : somme cumulée des excès au-dessus de ``cusum_k`` — sensible aux petits
     décalages persistants de la moyenne.
3. **Seuil** : ``marge × quantile q`` du score lissé sur la calibration (saine).
4. **Persistance** : alerte si au moins ``k_on`` des ``n_on`` dernières fenêtres dépassent.
5. **Hystérésis** : retour à la normale seulement sous ``off_ratio × seuil`` pendant
   ``n_off`` fenêtres (pas de clignotement autour du seuil).
6. **Écrêtage** (``clip_factor``) : avant lissage, le score normalisé est plafonné à
   ``clip_factor × seuil``. Un pic bref (fenêtres de fin de chauffe le matin) ne peut plus
   faire franchir le seuil à la moyenne mobile ; une dégradation durable, si.
7. **Sévérité** selon le rapport score lissé (non écrêté) / seuil.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Literal

import numpy as np
import pandas as pd

Smoothing = Literal["none", "ewma", "cusum"]
SEVERITIES = ("low", "medium", "high", "critical")
SEVERITY_RATIOS = (1.0, 2.0, 4.0, 8.0)


@dataclass(frozen=True)
class AlarmPolicy:
    """Paramètres de la logique d'alerte."""

    smoothing: Smoothing = "ewma"
    ewma_alpha: float = 0.05
    cusum_k: float = 1.0
    quantile: float = 0.995
    margin: float = 1.5
    k_on: int = 3
    n_on: int = 4
    off_ratio: float = 0.7
    n_off: int = 6
    clip_factor: float | None = 2.0  # None = pas d'écrêtage

    def to_dict(self) -> dict[str, object]:
        return asdict(self)


@dataclass
class Calibration:
    """Statistiques de calibration (période saine)."""

    median: float
    mad: float
    threshold: float


def normalize(scores: np.ndarray, median: float, mad: float) -> np.ndarray:
    return (scores - median) / mad


def smooth(x: np.ndarray, policy: AlarmPolicy, clip: float | None = None) -> np.ndarray:
    """Lissage du score normalisé (les NaN — fenêtres non évaluables — sont sautés)."""
    if clip is not None:
        x = np.minimum(x, clip)
    out = np.full(len(x), np.nan)
    state = 0.0
    started = False
    for i, v in enumerate(x):
        if np.isnan(v):
            out[i] = state if started else np.nan
            continue
        if policy.smoothing == "none":
            state = v
        elif policy.smoothing == "ewma":
            state = v if not started else policy.ewma_alpha * v + (1 - policy.ewma_alpha) * state
        else:  # cusum
            state = max(0.0, state + v - policy.cusum_k)
        started = True
        out[i] = state
    return out


def calibrate(scores: np.ndarray, policy: AlarmPolicy) -> Calibration:
    """Calcule normalisation et seuil sur les scores de la période de calibration."""
    valid = scores[~np.isnan(scores)]
    median = float(np.median(valid))
    mad = float(np.median(np.abs(valid - median)) * 1.4826) or 1e-9
    smoothed = smooth(normalize(scores, median, mad), policy)
    ref = float(np.nanquantile(smoothed, policy.quantile))
    base = ref if policy.smoothing == "cusum" else max(ref, 1.0)
    return Calibration(median=median, mad=mad, threshold=policy.margin * max(base, 1e-6))


def apply_policy(scores: np.ndarray, calibration: Calibration, policy: AlarmPolicy) -> pd.DataFrame:
    """Score normalisé, lissé, état d'alerte et sévérité pour une suite de fenêtres."""
    x = normalize(scores, calibration.median, calibration.mad)
    thr = calibration.threshold
    clip = policy.clip_factor * thr if policy.clip_factor else None
    s = smooth(x, policy, clip=clip)  # décision d'alerte (écrêté)
    s_display = smooth(x, policy) if clip is not None else s  # sévérité, courbes
    above = np.nan_to_num(s, nan=-np.inf) > thr
    below_off = np.nan_to_num(s, nan=np.inf) < policy.off_ratio * thr
    alarm = np.zeros(len(s), dtype=bool)
    active = False
    for i in range(len(s)):
        recent_on = above[max(0, i - policy.n_on + 1) : i + 1]
        recent_off = below_off[max(0, i - policy.n_off + 1) : i + 1]
        if not active and recent_on.sum() >= policy.k_on:
            active = True
        elif active and len(recent_off) == policy.n_off and recent_off.all():
            active = False
        alarm[i] = active
    ratio = s_display / thr
    severity = np.full(len(s), None, dtype=object)
    for level, r in zip(SEVERITIES, SEVERITY_RATIOS, strict=True):
        severity[alarm & (np.nan_to_num(ratio) >= r)] = level
    severity[alarm & (severity == None)] = "low"  # noqa: E711 - comparaison élément par élément
    return pd.DataFrame(
        {
            "score": scores,
            "normalized": x,
            "smoothed": s_display,
            "decision": s,
            "alarm": alarm,
            "severity": severity,
        }
    )


def alarm_events(
    times: pd.DatetimeIndex, alarm: np.ndarray
) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Intervalles [début, fin] des alertes."""
    events: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    start: pd.Timestamp | None = None
    for i, (t, a) in enumerate(zip(times, alarm, strict=True)):
        if a and start is None:
            start = t
        elif not a and start is not None:
            events.append((start, times[i - 1]))
            start = None
    if start is not None:
        events.append((start, times[-1]))
    return events
