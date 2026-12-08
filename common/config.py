"""Chargement et validation de la configuration du parc (``config/fleet.yaml``)."""

from __future__ import annotations

from datetime import date, time
from pathlib import Path
from typing import Literal, Self

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

SensorName = Literal["vibration_rms", "temperature_c", "current_a", "rpm"]
FailureMode = Literal["bearing_defect", "unbalance", "overheating", "wear"]
Criticality = Literal["low", "medium", "high"]
SENSORS: tuple[SensorName, ...] = ("vibration_rms", "temperature_c", "current_a", "rpm")


class _Strict(BaseModel):
    """Base : refuse les champs inconnus (fautes de frappe dans le YAML)."""

    model_config = ConfigDict(extra="forbid", frozen=True)


class SensorValues(_Strict):
    """Valeur par capteur."""

    vibration_rms: float
    temperature_c: float
    current_a: float
    rpm: float


class MachineType(_Strict):
    """Type de machine : valeurs nominales, bornes physiques, modes de défaillance."""

    label: str
    nominal: SensorValues
    bounds: dict[SensorName, tuple[float, float]]
    failure_modes: list[FailureMode] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_bounds(self) -> Self:
        missing = set(SENSORS) - set(self.bounds)
        if missing:
            raise ValueError(f"bornes manquantes pour : {sorted(missing)}")
        for sensor, (low, high) in self.bounds.items():
            if low >= high:
                raise ValueError(f"{sensor} : borne basse {low} >= borne haute {high}")
            value = getattr(self.nominal, sensor)
            if not low <= value <= high:
                raise ValueError(f"{sensor} : nominal {value} hors bornes [{low}, {high}]")
        return self


class LineSchedule(_Strict):
    """Planning de production d'une ligne (heures UTC)."""

    working_days: list[int] = Field(min_length=1)
    shift_start: time
    shift_end: time

    @field_validator("working_days")
    @classmethod
    def _check_days(cls, days: list[int]) -> list[int]:
        if any(d < 0 or d > 6 for d in days) or len(set(days)) != len(days):
            raise ValueError("working_days : entiers distincts entre 0 (lundi) et 6 (dimanche)")
        return sorted(days)

    @model_validator(mode="after")
    def _check_shift(self) -> Self:
        if self.shift_start >= self.shift_end:
            raise ValueError(
                "shift_start doit précéder shift_end (pas de poste de nuit pour l'instant)"
            )
        return self


class SensorFault(_Strict):
    """Défaut de capteur persistant à simuler (indépendant de l'usure)."""

    sensor: SensorName
    fault: Literal["stuck", "calibration_drift", "disconnected"]


def _check_range(value: tuple[float, float], name: str) -> tuple[float, float]:
    low, high = value
    if low < 0 or low > high:
        raise ValueError(f"{name} : intervalle [{low}, {high}] invalide (0 <= bas <= haut)")
    return value


Range = tuple[float, float]


class Scenario(_Strict):
    """Scénario de simulation d'une machine.

    ``failure_after_end_days`` et ``lead_days`` surchargent les valeurs par défaut de
    ``simulation.degradation`` pour piloter l'urgence du scénario de démo.
    """

    kind: Literal["healthy", "degradation"]
    failure_mode: FailureMode | None = None
    sensor_fault: SensorFault | None = None
    failure_after_end_days: Range | None = None
    lead_days: Range | None = None

    @model_validator(mode="after")
    def _check_mode(self) -> Self:
        if self.kind == "degradation" and self.failure_mode is None:
            raise ValueError("un scénario 'degradation' exige un failure_mode")
        if self.kind == "healthy" and self.failure_mode is not None:
            raise ValueError("un scénario 'healthy' ne doit pas avoir de failure_mode")
        if self.kind == "healthy" and (self.failure_after_end_days or self.lead_days):
            raise ValueError("un scénario 'healthy' n'a pas de date de panne")
        for name in ("failure_after_end_days", "lead_days"):
            value = getattr(self, name)
            if value is not None:
                _check_range(value, name)
        return self


class Machine(_Strict):
    """Machine du parc."""

    id: str = Field(pattern=r"^[A-Z]+-\d{2}$")
    type: str
    line: str
    criticality: Criticality
    install_date: date
    scenario: Scenario


class SparePart(_Strict):
    """Pièce de rechange."""

    part_id: str
    name: str
    machine_type: str
    failure_modes: list[FailureMode] = Field(min_length=1)
    stock_qty: int = Field(ge=0)
    lead_time_days: int = Field(ge=0)


class ScheduleSettings(_Strict):
    """Paramètres de génération du planning de production."""

    horizon_days: int = Field(gt=0, le=365)


class DegradationSettings(_Strict):
    """Tirage des dates de dérive et de panne (mode parc)."""

    failure_after_end_days: Range = (2.0, 10.0)  # panne après la fin de l'historique
    lead_days: Range = (10.0, 25.0)  # durée entre le début de dérive et la panne

    @model_validator(mode="after")
    def _check(self) -> Self:
        _check_range(self.failure_after_end_days, "failure_after_end_days")
        _check_range(self.lead_days, "lead_days")
        return self


class SimulationSettings(_Strict):
    """Paramètres du générateur synthétique."""

    sampling_period_s: int = Field(default=60, ge=1, le=3600)
    duration_days: float = Field(default=60.0, gt=0, le=730)
    nominal_spread: float = Field(default=0.03, ge=0, le=0.2)  # écart entre machines jumelles
    ambient_c: float = 20.0
    degradation: DegradationSettings = DegradationSettings()


class DataQualitySettings(_Strict):
    """Taux des défauts de données injectés (par capteur et par machine)."""

    spike_rate: float = Field(default=0.002, ge=0, le=0.1)  # fraction de points
    impossible_rate: float = Field(default=0.0005, ge=0, le=0.1)
    missing_burst_rate: float = Field(default=0.0005, ge=0, le=0.1)  # débuts de rafale / point
    missing_burst_len: tuple[int, int] = (1, 5)  # messages perdus consécutifs
    dropouts_per_machine: tuple[int, int] = (0, 2)  # capteur déconnecté
    dropout_hours: Range = (2.0, 12.0)
    stuck_per_machine: tuple[int, int] = (0, 1)  # capteur figé
    stuck_hours: Range = (1.0, 6.0)
    calibration_drift_per_machine: tuple[int, int] = (0, 1)
    calibration_drift_ramp_days: Range = (2.0, 7.0)
    calibration_drift_offset: Range = (0.05, 0.15)  # fraction du nominal
    clock_skew_rate: float = Field(default=0.0005, ge=0, le=0.1)
    clock_skew_days: Range = (1.0, 30.0)
    duplicate_rate: float = Field(default=0.002, ge=0, le=0.1)


class FleetConfig(_Strict):
    """Configuration complète du parc, avec contrôles de cohérence croisés."""

    site: str
    schedule: ScheduleSettings
    simulation: SimulationSettings = SimulationSettings()
    data_quality: DataQualitySettings = DataQualitySettings()
    lines: dict[str, LineSchedule]
    machine_types: dict[str, MachineType]
    spare_parts: list[SparePart]
    machines: list[Machine] = Field(min_length=1)

    @model_validator(mode="after")
    def _check_references(self) -> Self:
        ids = [m.id for m in self.machines]
        if len(set(ids)) != len(ids):
            raise ValueError("identifiants de machine en double")
        part_ids = [p.part_id for p in self.spare_parts]
        if len(set(part_ids)) != len(part_ids):
            raise ValueError("identifiants de pièce en double")
        for m in self.machines:
            if m.type not in self.machine_types:
                raise ValueError(f"{m.id} : type inconnu '{m.type}'")
            if m.line not in self.lines:
                raise ValueError(f"{m.id} : ligne inconnue '{m.line}'")
            mode = m.scenario.failure_mode
            if mode is not None and mode not in self.machine_types[m.type].failure_modes:
                raise ValueError(f"{m.id} : mode '{mode}' non prévu pour le type '{m.type}'")
        for p in self.spare_parts:
            if p.machine_type not in self.machine_types:
                raise ValueError(f"{p.part_id} : type inconnu '{p.machine_type}'")
        return self

    def machine(self, machine_id: str) -> Machine:
        """Retourne la machine ``machine_id`` (KeyError si absente)."""
        for m in self.machines:
            if m.id == machine_id:
                return m
        raise KeyError(machine_id)


def load_fleet_config(path: str | Path) -> FleetConfig:
    """Charge et valide le fichier YAML du parc."""
    with Path(path).open(encoding="utf-8") as f:
        raw = yaml.safe_load(f)
    return FleetConfig.model_validate(raw)
