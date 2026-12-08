"""Injection des défauts de qualité de données, avec étiquetage exhaustif (vérité terrain).

À partir de la série propre d'une machine, produit :

- le **journal des messages** tel qu'il sera diffusé (lignes perdues, doublons, horodatages
  aberrants, valeurs nulles ou corrompues) ;
- la **liste des labels** : chaque défaut injecté avec son capteur, son début, sa fin, son type.

Types de défauts (``defect``) :

============== ========== ==========================================================
défaut         portée     effet
============== ========== ==========================================================
spike          point      valeur + 0,5 à 3 × nominal (reste dans les bornes physiques)
impossible     point      valeur hors bornes physiques (négative ou trop grande)
stuck          intervalle capteur figé sur sa dernière valeur
dropout        intervalle capteur déconnecté : valeurs nulles
calib_drift    intervalle décalage additif croissant puis constant jusqu'à la fin
missing        message    rafale de messages perdus (lignes absentes)
duplicate      message    message envoyé deux fois
clock_skew     message    horodatage décalé de plusieurs jours (horloge déréglée)
============== ========== ==========================================================

Un capteur « vibration » est un accéléromètre qui fournit trois valeurs
(``vibration_rms``, ``vib_1x``, ``vib_hf``) : figé ou déconnecté, il l'est pour les trois.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any

import numpy as np
import pandas as pd

from common.config import DataQualitySettings, MachineType, SensorFault
from simulator.physics import MEASURE_COLS

MAIN_SENSORS: tuple[str, ...] = ("vibration_rms", "temperature_c", "current_a", "rpm")
SENSOR_GROUPS: dict[str, tuple[str, ...]] = {
    "vibration_rms": ("vibration_rms", "vib_1x", "vib_hf"),
    "temperature_c": ("temperature_c",),
    "current_a": ("current_a",),
    "rpm": ("rpm",),
}
STUCK_SENSORS = ("vibration_rms", "temperature_c", "current_a")
DRIFT_SENSORS = ("temperature_c", "current_a")


@dataclass
class Label:
    """Un défaut injecté (bornes incluses)."""

    machine_id: str
    defect: str
    start: pd.Timestamp
    end: pd.Timestamp
    n_points: int
    sensor: str | None = None  # None = défaut au niveau du message
    source: str = "injected"  # 'injected' ou 'scenario' (défaut prévu par fleet.yaml)
    detail: dict[str, Any] = field(default_factory=dict)


@dataclass
class InjectionResult:
    """Sortie de l'injection pour une machine."""

    messages: pd.DataFrame  # colonnes : emitted_at, time, machine_id, MEASURE_COLS
    labels: list[Label]


class _Injector:
    """État de l'injection pour une machine (occupation des capteurs, labels)."""

    def __init__(
        self,
        rng: np.random.Generator,
        clean: pd.DataFrame,
        machine_id: str,
        machine_type: MachineType,
        nominal: dict[str, float],
    ) -> None:
        self.rng = rng
        self.machine_id = machine_id
        self.machine_type = machine_type
        self.nominal = nominal
        self.times = clean.index
        self.n = len(clean)
        self.dt_s = float((self.times[1] - self.times[0]) / pd.Timedelta(seconds=1))
        self.running = clean["running"].to_numpy()
        self.values = {c: clean[c].to_numpy(dtype=float).copy() for c in MEASURE_COLS}
        self.busy = {s: np.zeros(self.n, dtype=bool) for s in MAIN_SENSORS}
        self.row_busy = np.zeros(self.n, dtype=bool)  # défauts niveau message
        self.labels: list[Label] = []

    # -- utilitaires -------------------------------------------------------------------
    def _points(self, hours: float) -> int:
        return max(1, round(hours * 3600 / self.dt_s))

    def _label(self, defect: str, i0: int, i1: int, sensor: str | None, **kw: Any) -> None:
        self.labels.append(
            Label(
                machine_id=self.machine_id,
                defect=defect,
                start=self.times[i0],
                end=self.times[i1],
                n_points=i1 - i0 + 1,
                sensor=sensor,
                source=kw.pop("source", "injected"),
                detail=kw,
            )
        )

    def _free_window(
        self, sensor: str | None, length: int, need_running: bool = False
    ) -> int | None:
        """Début aléatoire d'une fenêtre libre de ``length`` points (None si introuvable)."""
        if length >= self.n:
            return None
        busy = self._busy_mask(sensor)
        for _ in range(100):
            i0 = int(self.rng.integers(0, self.n - length))
            if need_running and not self.running[i0]:
                continue
            if not np.any(busy[i0 : i0 + length]):
                return i0
        return None

    def _busy_mask(self, sensor: str | None) -> np.ndarray:
        """Points déjà pris : pour un capteur, ou pour tout le message si ``sensor`` est None."""
        if sensor is None:
            return self.row_busy | np.any(list(self.busy.values()), axis=0)
        return self.row_busy | self.busy[sensor]

    def _free_points(self, sensor: str | None, count: int) -> np.ndarray:
        """``count`` indices libres tirés sans remise."""
        candidates = np.flatnonzero(~self._busy_mask(sensor))
        count = min(count, len(candidates))
        return np.sort(self.rng.choice(candidates, size=count, replace=False))

    def _count(self, rate: float) -> int:
        return int(self.rng.binomial(self.n, rate))

    def _between(self, bounds: tuple[float, float]) -> float:
        return float(self.rng.uniform(*bounds))

    def _int_between(self, bounds: tuple[int, int]) -> int:
        return int(self.rng.integers(bounds[0], bounds[1] + 1))

    # -- défauts sur intervalle -----------------------------------------------------------
    def stuck(self, sensor: str, i0: int, length: int, source: str = "injected") -> None:
        i1 = min(i0 + length, self.n) - 1
        for col in SENSOR_GROUPS[sensor]:
            self.values[col][i0 : i1 + 1] = self.values[col][i0]
        self.busy[sensor][i0 : i1 + 1] = True
        self._label("stuck", i0, i1, sensor, source=source, value=self.values[sensor][i0])

    def dropout(self, sensor: str, i0: int, length: int, source: str = "injected") -> None:
        i1 = min(i0 + length, self.n) - 1
        for col in SENSOR_GROUPS[sensor]:
            self.values[col][i0 : i1 + 1] = np.nan
        self.busy[sensor][i0 : i1 + 1] = True
        self._label("dropout", i0, i1, sensor, source=source)

    def calib_drift(self, sensor: str, i0: int, ramp: int, offset: float, source: str) -> None:
        """Décalage additif : rampe linéaire sur ``ramp`` points puis palier jusqu'à la fin."""
        k = np.arange(self.n - i0)
        delta = offset * np.minimum(k / ramp, 1.0)
        self.values[sensor][i0:] += delta
        # Pas de marquage « busy » : la dérive se cumule avec les autres défauts.
        self._label(
            "calib_drift", i0, self.n - 1, sensor, source=source, offset=offset, ramp_points=ramp
        )

    # -- scénario ------------------------------------------------------------------------
    def scenario_fault(self, fault: SensorFault) -> None:
        """Défaut de capteur prévu par le scénario : sur les 2 à 4 derniers jours."""
        length = self._points(self._between((48.0, 96.0)))
        i0 = self.n - length
        if fault.sensor == "rpm" and fault.fault == "stuck":
            raise ValueError("un compteur de tours figé n'est pas simulé")
        if fault.fault == "stuck":
            self.stuck(fault.sensor, i0, length, source="scenario")
        elif fault.fault == "disconnected":
            self.dropout(fault.sensor, i0, length, source="scenario")
        else:
            offset = 0.15 * self.nominal[fault.sensor] * self.rng.choice([-1, 1])
            self.calib_drift(fault.sensor, i0, length // 2, offset, source="scenario")

    # -- défauts aléatoires ----------------------------------------------------------------
    def random_drifts(self, dq: DataQualitySettings) -> None:
        """Dérives de calibration, appliquées en premier (un capteur figé reste constant)."""
        for _ in range(self._int_between(dq.calibration_drift_per_machine)):
            sensor = str(self.rng.choice(DRIFT_SENSORS))
            ramp = self._points(24 * self._between(dq.calibration_drift_ramp_days))
            # la dérive commence dans la première moitié pour laisser le temps de la voir
            i0 = int(self.rng.integers(self.n // 10, self.n // 2))
            sign = self.rng.choice([-1.0, 1.0])
            offset = sign * self._between(dq.calibration_drift_offset) * self.nominal[sensor]
            self.calib_drift(sensor, i0, ramp, float(offset), source="injected")

    def random_intervals(self, dq: DataQualitySettings) -> None:
        for _ in range(self._int_between(dq.dropouts_per_machine)):
            sensor = str(self.rng.choice(MAIN_SENSORS))
            length = self._points(self._between(dq.dropout_hours))
            i0 = self._free_window(sensor, length)
            if i0 is not None:
                self.dropout(sensor, i0, length)
        for _ in range(self._int_between(dq.stuck_per_machine)):
            sensor = str(self.rng.choice(STUCK_SENSORS))
            length = self._points(self._between(dq.stuck_hours))
            i0 = self._free_window(sensor, length, need_running=True)
            if i0 is not None:
                self.stuck(sensor, i0, length)

    def random_points(self, dq: DataQualitySettings) -> None:
        bounds = self.machine_type.bounds
        for sensor in MAIN_SENSORS:
            low, high = bounds[sensor]  # type: ignore[index]
            for i in self._free_points(sensor, self._count(dq.impossible_rate)):
                if self.rng.random() < 0.5:
                    value = high * self.rng.uniform(1.2, 3.0)
                else:
                    value = low - self.rng.uniform(5.0, 100.0)
                self.values[sensor][i] = value
                self.busy[sensor][i] = True
                self._label("impossible", i, i, sensor, value=float(value))
            for i in self._free_points(sensor, self._count(dq.spike_rate)):
                bump = self.rng.uniform(0.5, 3.0) * self.nominal[sensor]
                value = min(self.values[sensor][i] + bump, 0.95 * high)
                self.values[sensor][i] = value
                self.busy[sensor][i] = True
                self._label("spike", i, i, sensor, value=float(value))

    def message_level(self, dq: DataQualitySettings) -> pd.DataFrame:
        """Pertes, doublons et horodatages aberrants ; retourne le journal des messages."""
        keep = np.ones(self.n, dtype=bool)
        for _ in range(self._count(dq.missing_burst_rate)):
            length = self._int_between(dq.missing_burst_len)
            i0 = self._free_window(None, length)
            if i0 is None:
                continue
            keep[i0 : i0 + length] = False
            self.row_busy[i0 : i0 + length] = True
            self._label("missing", i0, i0 + length - 1, None)

        dup_idx = self._free_points(None, self._count(dq.duplicate_rate))
        self.row_busy[dup_idx] = True
        for i in dup_idx:
            self._label("duplicate", i, i, None)

        skew_idx = self._free_points(None, self._count(dq.clock_skew_rate))
        self.row_busy[skew_idx] = True
        msg_time = self.times.to_numpy().copy()
        for i in skew_idx:
            sign = self.rng.choice([-1, 1])
            shift = pd.Timedelta(days=float(sign * self._between(dq.clock_skew_days)))
            msg_time[i] = (self.times[i] + shift).to_datetime64()
            self._label("clock_skew", i, i, None, sent_time=str(self.times[i] + shift))

        frame = pd.DataFrame({"emitted_at": self.times, "time": msg_time})
        frame["time"] = pd.to_datetime(frame["time"], utc=True)
        frame["machine_id"] = self.machine_id
        for col in MEASURE_COLS:
            frame[col] = self.values[col]
        frame = frame[keep]
        duplicates = frame.loc[frame.index.isin(dup_idx)]
        return (
            pd.concat([frame, duplicates])
            .sort_values("emitted_at", kind="stable")
            .reset_index(drop=True)
        )


def inject_defects(
    rng: np.random.Generator,
    clean: pd.DataFrame,
    machine_id: str,
    machine_type: MachineType,
    nominal: dict[str, float],
    dq: DataQualitySettings,
    scenario_fault: SensorFault | None = None,
) -> InjectionResult:
    """Injecte les défauts dans la série propre ``clean`` d'une machine.

    L'ordre est fixe (dérives, scénario, intervalles, points, messages) pour garantir la
    reproductibilité à graine égale et éviter que deux défauts se chevauchent.
    """
    inj = _Injector(rng, clean, machine_id, machine_type, nominal)
    inj.random_drifts(dq)
    if scenario_fault is not None:
        inj.scenario_fault(scenario_fault)
    inj.random_intervals(dq)
    inj.random_points(dq)
    messages = inj.message_level(dq)
    return InjectionResult(messages=messages, labels=inj.labels)


def labels_to_frame(labels: list[Label]) -> pd.DataFrame:
    """Convertit les labels en DataFrame (``detail`` sérialisé en JSON)."""
    import json

    rows = []
    for label in labels:
        row = asdict(label)
        row["detail"] = json.dumps(row["detail"], default=str)
        rows.append(row)
    columns = [f for f in Label.__dataclass_fields__]
    return pd.DataFrame(rows, columns=columns)
