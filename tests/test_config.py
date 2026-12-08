"""Tests de validation de la configuration du parc."""

from __future__ import annotations

import copy
from pathlib import Path
from typing import Any

import pytest
import yaml
from pydantic import ValidationError

from common.config import FleetConfig, load_fleet_config

FLEET_PATH = Path(__file__).resolve().parents[1] / "config" / "fleet.yaml"


@pytest.fixture
def raw_fleet() -> dict[str, Any]:
    """Contenu brut du fichier de parc, modifiable par chaque test."""
    return yaml.safe_load(FLEET_PATH.read_text(encoding="utf-8"))


def test_reference_fleet_is_valid() -> None:
    fleet = load_fleet_config(FLEET_PATH)
    assert len(fleet.machines) == 6
    assert set(fleet.machine_types) == {"pump", "motor", "compressor"}
    assert fleet.machine("PUMP-01").scenario.failure_mode == "bearing_defect"
    assert fleet.machine("COMP-02").scenario.sensor_fault is not None


def test_every_failure_scenario_has_a_spare_part() -> None:
    fleet = load_fleet_config(FLEET_PATH)
    for m in fleet.machines:
        mode = m.scenario.failure_mode
        if mode is None:
            continue
        parts = [
            p for p in fleet.spare_parts if p.machine_type == m.type and mode in p.failure_modes
        ]
        assert parts, f"aucune pièce pour {m.id} ({m.type}, {mode})"


def _mutate(raw: dict[str, Any], path: list[str | int], value: Any) -> dict[str, Any]:
    data = copy.deepcopy(raw)
    node: Any = data
    for key in path[:-1]:
        node = node[key]
    node[path[-1]] = value
    return data


@pytest.mark.parametrize(
    ("path", "value", "message"),
    [
        (["machines", 0, "criticality"], "extreme", "criticality"),
        (["machines", 0, "type"], "turbine", "type inconnu"),
        (["machines", 0, "line"], "L9", "ligne inconnue"),
        (["machines", 1, "id"], "PUMP-01", "double"),
        (["machines", 0, "scenario"], {"kind": "degradation"}, "failure_mode"),
        (["machines", 1, "scenario"], {"kind": "healthy", "failure_mode": "wear"}, "healthy"),
        (["machines", 0, "scenario", "failure_mode"], "wear", "non prévu"),
        (["machine_types", "pump", "bounds", "rpm"], [3600.0, 0.0], "borne basse"),
        (["machine_types", "pump", "nominal", "temperature_c"], 500.0, "hors bornes"),
        (["lines", "L1", "working_days"], [0, 7], "working_days"),
        (["spare_parts", 0, "stock_qty"], -1, "stock_qty"),
    ],
)
def test_invalid_config_is_rejected(
    raw_fleet: dict[str, Any], path: list[str | int], value: Any, message: str
) -> None:
    with pytest.raises(ValidationError, match=message):
        FleetConfig.model_validate(_mutate(raw_fleet, path, value))


def test_unknown_field_is_rejected(raw_fleet: dict[str, Any]) -> None:
    raw_fleet["machines"][0]["critcality"] = "high"  # faute de frappe
    with pytest.raises(ValidationError, match="critcality"):
        FleetConfig.model_validate(raw_fleet)
