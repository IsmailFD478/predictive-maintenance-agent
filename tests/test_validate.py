"""Tests des règles de validation de l'ingestion."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from common.config import FleetConfig, load_fleet_config
from ingestion.validate import ClockGuard, Rejection, TelemetryMessage, parse_message, process

FLEET_PATH = Path(__file__).resolve().parents[1] / "config" / "fleet.yaml"
TOPIC = "factory/site1/L1/PUMP-01/telemetry"
NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)


@pytest.fixture(scope="module")
def fleet() -> FleetConfig:
    return load_fleet_config(FLEET_PATH)


def payload(**overrides: Any) -> str:
    body: dict[str, Any] = {
        "machine_id": "PUMP-01",
        "timestamp": "2026-12-08T11:00:00Z",
        "vibration_rms": 2.31,
        "vib_1x": 1.2,
        "vib_hf": 0.7,
        "temperature_c": 64.2,
        "current_a": 12.8,
        "rpm": 1480,
    }
    body.update(overrides)
    return json.dumps(body)


def test_valid_message(fleet: FleetConfig) -> None:
    accepted, rejections = process(TOPIC, payload(), fleet, ClockGuard(), NOW)
    assert rejections == []
    assert accepted is not None
    assert accepted.row["machine_id"] == "PUMP-01"
    assert accepted.row["rpm"] == 1480.0


@pytest.mark.parametrize(
    ("topic", "body", "reason"),
    [
        (TOPIC, "{not json", "malformed_json"),
        (TOPIC, "[1, 2]", "malformed_json"),
        (TOPIC, payload(timestamp="hier"), "schema"),
        (TOPIC, payload(timestamp="2026-12-08T11:00:00"), "schema"),  # sans fuseau
        (TOPIC, payload(rpm="vite"), "schema"),
        ("factory/site1/L1/PUMP-01", payload(), "bad_topic"),
        ("factory/site1/L1/PUMP-02/telemetry", payload(), "topic_mismatch"),
        ("factory/site1/L2/PUMP-01/telemetry", payload(), "topic_mismatch"),
        ("factory/site1/L1/PUMP-99/telemetry", payload(machine_id="PUMP-99"), "unknown_machine"),
    ],
)
def test_rejected_messages(fleet: FleetConfig, topic: str, body: str, reason: str) -> None:
    accepted, rejections = process(topic, body, fleet, ClockGuard(), NOW)
    assert accepted is None
    assert [r.reason for r in rejections] == [reason]


def test_out_of_bounds_values_are_nulled(fleet: FleetConfig) -> None:
    accepted, rejections = process(
        TOPIC, payload(temperature_c=-80.0, vib_hf=500.0), fleet, ClockGuard(), NOW
    )
    assert accepted is not None
    assert accepted.row["temperature_c"] is None
    assert accepted.row["vib_hf"] is None
    assert accepted.row["current_a"] == 12.8
    assert [r.reason for r in rejections] == ["out_of_bounds"]
    assert rejections[0].detail == {"temperature_c": -80.0, "vib_hf": 500.0}


def test_null_and_nan_values_are_missing(fleet: FleetConfig) -> None:
    msg = parse_message(TOPIC, payload(current_a=None).replace("12.8", "NaN"), fleet)
    assert isinstance(msg, TelemetryMessage)
    assert msg.current_a is None


class TestClockGuard:
    def test_future_rejected(self) -> None:
        guard = ClockGuard()
        assert guard.check("M", NOW + timedelta(minutes=10), NOW) == "clock_future"
        assert guard.check("M", NOW + timedelta(minutes=2), NOW) is None

    def test_backward_and_out_of_order(self) -> None:
        guard = ClockGuard()
        t = NOW - timedelta(days=1)
        assert guard.check("M", t, NOW) is None
        assert guard.check("M", t - timedelta(minutes=5), NOW) is None  # léger désordre toléré
        assert guard.check("M", t - timedelta(days=3), NOW) == "clock_backward"
        assert guard.last["M"] == t

    def test_isolated_forward_jump_rejected_then_normal_resumes(self) -> None:
        guard = ClockGuard()
        t = NOW - timedelta(days=10)
        assert guard.check("M", t, NOW) is None
        assert guard.check("M", t + timedelta(days=5), NOW) == "clock_jump"
        assert guard.check("M", t + timedelta(minutes=1), NOW) is None

    def test_resync_after_real_outage(self) -> None:
        guard = ClockGuard(resync_count=3)
        t = NOW - timedelta(days=10)
        guard.check("M", t, NOW)
        later = t + timedelta(days=2)
        assert guard.check("M", later, NOW) == "clock_jump"
        assert guard.check("M", later + timedelta(minutes=1), NOW) == "clock_jump"
        assert guard.check("M", later + timedelta(minutes=2), NOW) is None
        assert guard.last["M"] == later + timedelta(minutes=2)

    def test_machines_are_independent(self) -> None:
        guard = ClockGuard()
        guard.check("A", NOW - timedelta(days=1), NOW)
        assert guard.check("B", NOW - timedelta(days=20), NOW) is None


def test_clock_rejection_carries_context(fleet: FleetConfig) -> None:
    guard = ClockGuard()
    process(TOPIC, payload(), fleet, guard, NOW)
    _, rejections = process(TOPIC, payload(timestamp="2026-11-01T00:00:00Z"), fleet, guard, NOW)
    assert rejections == [
        Rejection(
            "clock_backward",
            machine_id="PUMP-01",
            msg_time=datetime(2026, 11, 1, tzinfo=UTC),
        )
    ]
