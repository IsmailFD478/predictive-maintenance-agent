"""Modèle physique simplifié d'une machine tournante : comportement sain et dégradation.

Le modèle produit, pour une machine, les mesures « vraies » (sans défaut de données) :

- **charge** : processus AR(1) autour de 85 % pendant les postes de production, 0 à l'arrêt ;
- **régime** (tr/min) : quasi constant en marche, 0 à l'arrêt ;
- **courant** (A) : croît avec la charge ;
- **température** (°C) : modèle thermique du 1er ordre (constante de temps 30 min) vers
  une cible = ambiante (cycle jour/nuit) + échauffement dû à la charge et à la dégradation ;
- **vibration** (mm/s RMS) décomposée en trois bandes : ``vib_1x`` (fréquence de rotation),
  ``vib_hf`` (haute fréquence) et un résidu large bande ;
  ``vibration_rms = sqrt(vib_1x² + vib_hf² + résidu²)``.

La dégradation suit un indice de santé ``h`` ∈ [0, 1] (0 = sain, 1 = panne) dont la forme
dépend du mode de défaillance (voir ``FAILURE_EFFECTS``). Après la panne, la machine est arrêtée.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from common.config import FailureMode, LineSchedule, MachineType
from db.schedule import build_schedule

MEASURE_COLS: tuple[str, ...] = (
    "vibration_rms",
    "vib_1x",
    "vib_hf",
    "temperature_c",
    "current_a",
    "rpm",
)
TRUTH_COLS: tuple[str, ...] = ("running", "load", "health_index", "rul_hours")

LOAD_NOMINAL = 0.85  # charge à laquelle les valeurs nominales sont définies
LOAD_TAU_S = 2 * 3600.0  # mémoire du processus de charge
LOAD_SD = 0.05
THERMAL_TAU_S = 30 * 60.0  # constante de temps thermique
AMBIENT_DAILY_AMPLITUDE_C = 3.0
BACKGROUND_VIBRATION = 0.02  # mm/s transmis par les machines voisines (machine arrêtée)

# Répartition de l'énergie vibratoire saine entre les bandes (somme des carrés = 1)
V1X_SHARE = 0.60
VHF_SHARE = 0.35
VRES_SHARE = float(np.sqrt(1.0 - V1X_SHARE**2 - VHF_SHARE**2))


@dataclass(frozen=True)
class FailureEffect:
    """Signature d'un mode de défaillance, appliquée à h ∈ [0, 1] (machine en marche).

    Attributes:
        k: courbure de l'indice de santé (grand k = dégradation qui s'accélère à la fin).
        v1x: gain relatif de la bande 1× à la panne (``v1x * (1 + v1x_gain * h)``).
        vhf: gain relatif de la bande haute fréquence à la panne.
        temp_add_c: échauffement supplémentaire à la panne (°C).
        current: hausse relative du courant à la panne.
        current_power: exposant appliqué à h pour le courant (2 = effet tardif).
        vhf_noise: hausse de la dispersion (log) de la bande HF (chocs de roulement).
    """

    k: float
    v1x: float
    vhf: float
    temp_add_c: float
    current: float
    current_power: float = 1.0
    vhf_noise: float = 0.0


FAILURE_EFFECTS: dict[str, FailureEffect] = {
    "bearing_defect": FailureEffect(
        k=4.0, v1x=0.5, vhf=8.0, temp_add_c=15.0, current=0.03, vhf_noise=0.2
    ),
    "unbalance": FailureEffect(k=1.5, v1x=4.0, vhf=0.3, temp_add_c=3.0, current=0.02),
    "overheating": FailureEffect(
        k=2.5, v1x=0.0, vhf=0.5, temp_add_c=40.0, current=0.08, current_power=2.0
    ),
    "wear": FailureEffect(k=1.2, v1x=0.6, vhf=0.8, temp_add_c=8.0, current=0.20),
}


@dataclass(frozen=True)
class Degradation:
    """Trajectoire de dégradation : mode, début de dérive, instant de panne."""

    failure_mode: FailureMode
    onset: pd.Timestamp
    failure_time: pd.Timestamp


def seconds_since(times: pd.DatetimeIndex, ref: pd.Timestamp) -> np.ndarray:
    """Secondes écoulées depuis ``ref`` pour chaque instant (négatif avant ``ref``)."""
    return np.asarray((times - ref) / pd.Timedelta(seconds=1), dtype=float)


def health_index(times: pd.DatetimeIndex, degradation: Degradation | None) -> np.ndarray:
    """Indice de santé h(t) : 0 avant la dérive, 1 à la panne, forme exponentielle de pente k."""
    if degradation is None:
        return np.zeros(len(times))
    span = (degradation.failure_time - degradation.onset) / pd.Timedelta(seconds=1)
    x = np.clip(seconds_since(times, degradation.onset) / span, 0.0, 1.0)
    k = FAILURE_EFFECTS[degradation.failure_mode].k
    return np.expm1(k * x) / np.expm1(k)


def running_mask(times: pd.DatetimeIndex, line: LineSchedule) -> np.ndarray:
    """True quand la ligne est en production (créneau 'planned')."""
    first_day = times[0].date()
    n_days = (times[-1].normalize() - times[0].normalize()).days + 2
    slots = build_schedule(line, first_day, n_days)
    starts = pd.DatetimeIndex([s.start for s in slots])
    planned = np.array([s.status == "planned" for s in slots])
    idx = starts.searchsorted(times, side="right") - 1
    return planned[idx]


def _ar1(rng: np.random.Generator, n: int, dt_s: float, tau_s: float, mean: float, sd: float):
    """Processus AR(1) stationnaire de moyenne ``mean`` et écart-type ``sd``."""
    a = float(np.exp(-dt_s / tau_s))
    innovations = mean + sd * np.sqrt(1 - a**2) / (1 - a) * rng.standard_normal(n)
    innovations[0] = mean
    return pd.Series(innovations).ewm(alpha=1 - a, adjust=False).mean().to_numpy()


def _first_order(target: np.ndarray, dt_s: float, tau_s: float) -> np.ndarray:
    """Réponse d'un système du 1er ordre à une consigne échantillonnée."""
    alpha = 1 - float(np.exp(-dt_s / tau_s))
    return pd.Series(target).ewm(alpha=alpha, adjust=False).mean().to_numpy()


def perturb_nominal(
    rng: np.random.Generator, machine_type: MachineType, spread: float
) -> dict[str, float]:
    """Valeurs nominales propres à une machine (les machines jumelles diffèrent légèrement)."""
    nominal = machine_type.nominal.model_dump()
    out = {}
    for sensor, value in nominal.items():
        s = spread / 10 if sensor == "rpm" else spread
        out[sensor] = float(value * (1 + s * rng.standard_normal()))
    return out


def simulate_machine(
    rng: np.random.Generator,
    times: pd.DatetimeIndex,
    nominal: dict[str, float],
    line: LineSchedule,
    degradation: Degradation | None,
    ambient_c: float,
) -> pd.DataFrame:
    """Simule les mesures vraies d'une machine sur la grille ``times``.

    Returns:
        DataFrame indexé comme ``times`` avec les colonnes ``MEASURE_COLS`` + ``TRUTH_COLS``.
    """
    n = len(times)
    dt_s = float((times[1] - times[0]) / pd.Timedelta(seconds=1)) if n > 1 else 60.0

    running = running_mask(times, line)
    if degradation is not None:
        running &= np.asarray(times < degradation.failure_time)  # panne → arrêt

    load = np.clip(_ar1(rng, n, dt_s, LOAD_TAU_S, LOAD_NOMINAL, LOAD_SD), 0.6, 1.0)
    load = np.where(running, load, 0.0)
    load_ratio = load / LOAD_NOMINAL

    h = health_index(times, degradation)
    effect = (
        FAILURE_EFFECTS[degradation.failure_mode]
        if degradation is not None
        else FailureEffect(k=1.0, v1x=0.0, vhf=0.0, temp_add_c=0.0, current=0.0)
    )
    h_run = np.where(running, h, 0.0)  # la dégradation ne se voit qu'en marche

    # Régime
    rpm = nominal["rpm"] * (1 - 0.01 * (load_ratio - 1)) * (1 + 0.002 * rng.standard_normal(n))
    rpm = np.where(running, rpm, 0.0)

    # Courant
    i_nom = nominal["current_a"]
    current_run = (
        i_nom
        * (0.35 + 0.65 * load_ratio)
        * (1 + effect.current * h_run**effect.current_power)
        * (1 + 0.01 * rng.standard_normal(n))
    )
    current = np.where(running, current_run, np.abs(0.005 * i_nom * rng.standard_normal(n)))

    # Température : ambiante jour/nuit + échauffement, filtrée par l'inertie thermique
    hours = np.asarray(times.hour + times.minute / 60.0, dtype=float)
    ambient = ambient_c + AMBIENT_DAILY_AMPLITUDE_C * np.sin(2 * np.pi * (hours - 9) / 24)
    heating = (nominal["temperature_c"] - ambient_c) * (0.6 + 0.4 * load_ratio)
    target = ambient + np.where(running, heating + effect.temp_add_c * h_run, 0.0)
    temperature = _first_order(target, dt_s, THERMAL_TAU_S) + 0.3 * rng.standard_normal(n)

    # Vibration par bandes
    scale = np.where(running, nominal["vibration_rms"] * (0.8 + 0.2 * load_ratio), 0.0)
    vhf_sigma = 0.05 + effect.vhf_noise * h_run
    v1x = scale * V1X_SHARE * (1 + effect.v1x * h_run) * np.exp(0.05 * rng.standard_normal(n))
    vhf = scale * VHF_SHARE * (1 + effect.vhf * h_run) * np.exp(vhf_sigma * rng.standard_normal(n))
    vres = scale * VRES_SHARE * np.exp(0.05 * rng.standard_normal(n))
    bg = BACKGROUND_VIBRATION
    v1x = v1x + np.abs(bg * rng.standard_normal(n))
    vhf = vhf + np.abs(bg * rng.standard_normal(n))
    vres = vres + np.abs(bg * rng.standard_normal(n))
    vibration = np.sqrt(v1x**2 + vhf**2 + vres**2)

    if degradation is not None:
        rul = np.clip(-seconds_since(times, degradation.failure_time) / 3600.0, 0.0, None)
    else:
        rul = np.full(n, np.nan)

    return pd.DataFrame(
        {
            "vibration_rms": vibration,
            "vib_1x": v1x,
            "vib_hf": vhf,
            "temperature_c": temperature,
            "current_a": current,
            "rpm": rpm,
            "running": running,
            "load": load,
            "health_index": h,
            "rul_hours": rul,
        },
        index=times,
    )
