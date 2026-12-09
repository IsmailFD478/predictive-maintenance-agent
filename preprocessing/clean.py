"""Nettoyage des séries de télémétrie d'une machine (après ingestion).

Étapes, dans l'ordre :

1. **Grille régulière** : rééchantillonnage sur la période nominale ; messages absents → NaN.
2. **Capteur figé** : au moins ``stuck_min_points`` valeurs strictement identiques et non
   nulles (un capteur réel bruité ne répète jamais exactement sa valeur).
3. **Pics** : filtre de Hampel (écart à la médiane glissante centrée > k × MAD robuste).
4. **Dérive de calibration** (température, courant) : contrôle du « zéro » pendant les
   arrêts longs. Machine arrêtée depuis plusieurs heures, la température doit revenir à
   l'ambiante et le courant à ~0, **quel que soit l'état d'usure** (la dégradation ne se voit
   qu'en marche). Un écart à la référence des premiers jours révèle donc un décalage du
   capteur, qui est estimé, interpolé entre deux arrêts, puis retranché.
5. **Lacunes** : interpolation linéaire des trous courts (≤ ``max_interp_points``),
   les trous plus longs restent NaN (signalés).

Chaque valeur reçoit un code (``<col>_flag``) et un booléen ``<col>_imputed``.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

MEASURES: tuple[str, ...] = (
    "vibration_rms",
    "vib_1x",
    "vib_hf",
    "temperature_c",
    "current_a",
    "rpm",
)
DRIFT_SENSORS: tuple[str, ...] = ("temperature_c", "current_a")

OK, MISSING, OUT_OF_BOUNDS, SPIKE, STUCK, DRIFT = (
    "ok",
    "missing",
    "out_of_bounds",
    "spike",
    "stuck",
    "drift",
)


@dataclass(frozen=True)
class CleaningConfig:
    """Paramètres du nettoyage (choisis pour une période d'échantillonnage de 60 s)."""

    period_s: int = 60
    max_interp_points: int = 5  # trous ≤ 5 min interpolés
    stuck_min_points: int = 15
    hampel_half_window: int = 5  # fenêtre de 11 points (latence de 5 min en temps réel)
    hampel_k: float = 4.0
    hampel_mad_window: int = (
        61  # échelle du bruit estimée sur 1 h (un MAD sur 11 points est instable)
    )
    mad_floor_fraction: float = 0.02  # plancher du MAD, en fraction du nominal
    idle_min_hours: float = 4.0  # arrêt assez long pour que la machine soit froide
    idle_tail_minutes: int = 30  # fin d'arrêt utilisée pour la lecture du « zéro »
    reference_days: float = 7.0  # premiers jours supposés bien calibrés
    # seuil de dérive : absolu (°C) pour la température, fraction du nominal pour le courant
    drift_threshold_temperature_c: float = 1.5
    drift_threshold_current_fraction: float = 0.02
    # en dessous de cette fraction du seuil, l'écart est du bruit et n'est pas corrigé ;
    # entre les deux, il est corrigé sans être signalé (sinon le reste de dérive pendant la
    # rampe fausse les indicateurs de température / courant)
    drift_correction_deadband: float = 0.25


@dataclass
class CleaningResult:
    """Série nettoyée et diagnostics."""

    data: pd.DataFrame  # index = grille ; colonnes MEASURES, <col>_flag, <col>_imputed
    drift_offsets: dict[str, pd.Series] = field(default_factory=dict)  # offset estimé (index)
    drift_reference: dict[str, float] = field(default_factory=dict)  # lecture « zéro » de référence


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Intervalles [début, fin) des suites de True."""
    if not mask.any():
        return []
    padded = np.concatenate([[False], mask, [False]])
    edges = np.flatnonzero(np.diff(padded.astype(np.int8)))
    return list(zip(edges[::2], edges[1::2], strict=True))


def detect_stuck(x: np.ndarray, min_points: int) -> np.ndarray:
    """Points appartenant à une suite d'au moins ``min_points`` valeurs identiques non nulles."""
    same = np.zeros(len(x), dtype=bool)
    same[1:] = (x[1:] == x[:-1]) & (x[1:] != 0) & ~np.isnan(x[1:])
    out = np.zeros(len(x), dtype=bool)
    for start, end in _runs(same):
        # la suite inclut le point qui précède la première égalité
        if end - start + 1 >= min_points:
            out[start - 1 : end] = True
    return out


def detect_spikes(
    x: np.ndarray, half_window: int, k: float, floor: float, mad_window: int = 61
) -> np.ndarray:
    """Filtre de Hampel : écart à la médiane glissante centrée > k × σ robuste.

    La médiane locale (fenêtre courte) suit le signal. Le bruit σ est estimé sur une fenêtre
    plus longue à partir des **différences successives** : σ = 1,4826 × médiane(|Δx|) / √2.
    (Les écarts à une médiane locale qui inclut le point lui-même sous-estiment σ d'environ
    30 %, ce qui multiplie les fausses alertes.) ``floor`` évite σ = 0 machine arrêtée.
    """
    s = pd.Series(x)
    med = s.rolling(2 * half_window + 1, center=True, min_periods=3).median()
    deviation = (s - med).abs()
    mad_diff = s.diff().abs().rolling(mad_window, center=True, min_periods=5).median()
    sigma = np.maximum(1.4826 * mad_diff.to_numpy() / np.sqrt(2), floor)
    return np.nan_to_num(deviation.to_numpy() > k * sigma, nan=False).astype(bool)


def idle_zero_readings(
    sensor: np.ndarray, rpm: np.ndarray, times: pd.DatetimeIndex, cfg: CleaningConfig
) -> pd.Series:
    """Lecture du capteur à la fin de chaque arrêt long (médiane des dernières minutes).

    Seuls les arrêts terminés par un **redémarrage** sont retenus : la lecture se fait alors
    toujours juste avant le début de poste, donc à la même heure (même ambiante). Les trous
    courts du compteur de tours sont comblés pour ne pas couper un arrêt en deux.
    """
    min_points = int(cfg.idle_min_hours * 3600 / cfg.period_s)
    tail = int(cfg.idle_tail_minutes * 60 / cfg.period_s)
    rpm_filled, _ = interpolate_short_gaps(rpm, cfg.max_interp_points)
    rpm_filled = np.nan_to_num(rpm_filled, nan=-1.0)
    stopped = rpm_filled == 0.0
    readings = {}
    for start, end in _runs(stopped):
        if end - start < min_points or end >= len(rpm_filled) or rpm_filled[end] <= 0:
            continue
        values = sensor[end - tail : end]
        if np.count_nonzero(~np.isnan(values)) >= tail // 2:
            readings[times[end - 1]] = float(np.nanmedian(values))
    return pd.Series(readings, dtype=float)


def estimate_drift(
    sensor: np.ndarray,
    rpm: np.ndarray,
    times: pd.DatetimeIndex,
    threshold: float,
    cfg: CleaningConfig,
    reference: float | None = None,
) -> tuple[np.ndarray, pd.Series, float | None]:
    """Décalage estimé en chaque point (0 dans la zone morte), lectures d'arrêt, référence.

    ``reference`` : lecture « zéro » de référence connue (ex. apprise à l'entraînement et
    stockée avec le modèle). Par défaut, médiane des lectures des ``reference_days`` premiers
    jours de la série — à n'utiliser que sur un historique qui commence calibré.
    """
    readings = idle_zero_readings(sensor, rpm, times, cfg)
    if readings.empty:
        return np.zeros(len(times)), readings, reference
    if reference is None:
        ref_end = times[0] + pd.Timedelta(days=cfg.reference_days)
        first = readings[readings.index <= ref_end]
        if first.empty:
            return np.zeros(len(times)), readings, None
        reference = float(first.median())
    offsets = readings - reference
    offsets[offsets.abs() <= cfg.drift_correction_deadband * threshold] = 0.0  # bruit
    t_points = np.asarray((offsets.index - times[0]) / pd.Timedelta(seconds=1), dtype=float)
    t_all = np.asarray((times - times[0]) / pd.Timedelta(seconds=1), dtype=float)
    return np.interp(t_all, t_points, offsets.to_numpy()), offsets, reference


def interpolate_short_gaps(x: np.ndarray, max_points: int) -> tuple[np.ndarray, np.ndarray]:
    """Interpole linéairement les trous intérieurs de longueur ≤ ``max_points``."""
    out = x.copy()
    imputed = np.zeros(len(x), dtype=bool)
    idx = np.arange(len(x))
    valid = ~np.isnan(x)
    if valid.sum() < 2:
        return out, imputed
    for start, end in _runs(~valid):
        if start == 0 or end == len(x) or end - start > max_points:
            continue
        out[start:end] = np.interp(idx[start:end], [start - 1, end], [x[start - 1], x[end]])
        imputed[start:end] = True
    return out, imputed


def clean_machine(
    accepted: pd.DataFrame,
    nominal: dict[str, float],
    cfg: CleaningConfig | None = None,
    out_of_bounds: pd.DataFrame | None = None,
    grid: pd.DatetimeIndex | None = None,
    drift_reference: dict[str, float] | None = None,
) -> CleaningResult:
    """Nettoie la télémétrie acceptée d'une machine.

    Args:
        accepted: lignes acceptées par l'ingestion, colonnes ``time`` + ``MEASURES``.
        nominal: valeurs nominales du type de machine (plancher du filtre de Hampel,
            seuil de dérive du courant). Les bandes vibratoires utilisent la vibration.
        cfg: paramètres.
        out_of_bounds: booléens (index ``time``, colonnes ``MEASURES``) des valeurs retirées
            par l'ingestion, pour les distinguer des valeurs simplement absentes.
        grid: grille cible ; par défaut du premier au dernier horodatage reçu.
        drift_reference: lectures « zéro » de référence par capteur (température, courant),
            indispensables quand la série ne commence pas par une période bien calibrée
            (scoring en continu sur les derniers jours).
    """
    cfg = cfg or CleaningConfig()
    freq = pd.Timedelta(seconds=cfg.period_s)
    frame = accepted.set_index("time").sort_index()
    frame = frame[~frame.index.duplicated(keep="first")]
    if grid is None:
        grid = pd.date_range(frame.index.min(), frame.index.max(), freq=freq)
    frame = frame.reindex(grid)
    times = frame.index

    flags: dict[str, np.ndarray] = {}
    values: dict[str, np.ndarray] = {}
    for col in MEASURES:
        x = frame[col].to_numpy(dtype=float).copy()
        flag = np.where(np.isnan(x), MISSING, OK).astype(object)
        if out_of_bounds is not None and col in out_of_bounds:
            oob = out_of_bounds[col].reindex(times, fill_value=False).to_numpy(dtype=bool)
            flag[oob] = OUT_OF_BOUNDS
        stuck = detect_stuck(x, cfg.stuck_min_points)
        flag[stuck] = STUCK
        x[stuck] = np.nan
        scale = nominal["vibration_rms"] if col.startswith("vib") else nominal[col]
        spikes = detect_spikes(
            x,
            cfg.hampel_half_window,
            cfg.hampel_k,
            cfg.mad_floor_fraction * scale,
            cfg.hampel_mad_window,
        )
        flag[spikes] = SPIKE
        x[spikes] = np.nan
        values[col], flags[col] = x, flag

    offsets: dict[str, pd.Series] = {}
    references: dict[str, float] = {}
    corrections: dict[str, np.ndarray] = {}
    for col in DRIFT_SENSORS:
        threshold = (
            cfg.drift_threshold_temperature_c
            if col == "temperature_c"
            else cfg.drift_threshold_current_fraction * nominal["current_a"]
        )
        known = (drift_reference or {}).get(col)
        offset, readings, ref = estimate_drift(
            values[col], values["rpm"], times, threshold, cfg, reference=known
        )
        if ref is not None:
            references[col] = ref
        drifting = (np.abs(offset) > threshold) & (flags[col] == OK)  # signalé si significatif
        values[col] = values[col] - offset
        corrections[col] = offset
        flags[col][drifting] = DRIFT
        offsets[col] = readings

    out = pd.DataFrame(index=times)
    out.index.name = "time"
    for col in MEASURES:
        filled, imputed = interpolate_short_gaps(values[col], cfg.max_interp_points)
        out[col] = filled
        out[f"{col}_flag"] = flags[col]
        out[f"{col}_imputed"] = imputed
        if col in corrections:
            out[f"{col}_drift_offset"] = corrections[col]  # correction retranchée (0 = aucune)
    return CleaningResult(out, offsets, references)
