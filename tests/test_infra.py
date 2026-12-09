"""Tests d'intégration : nécessitent `make up` (stack docker compose démarrée)."""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Iterator

import paho.mqtt.client as mqtt
import psycopg
import pytest

from common.config import load_fleet_config
from common.settings import get_settings

pytestmark = pytest.mark.integration

EXPECTED_TABLES = {
    "machines",
    "telemetry",
    "features",
    "anomalies",
    "rul_predictions",
    "production_schedule",
    "spare_parts",
    "work_orders",
}
EXPECTED_HYPERTABLES = {"telemetry", "features", "rul_predictions", "anomaly_scores"}


@pytest.fixture(scope="module")
def conn() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_settings().postgres_dsn, connect_timeout=5) as c:
        yield c


def test_all_tables_exist(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "SELECT table_name FROM information_schema.tables WHERE table_schema = 'public'"
    ).fetchall()
    assert {r[0] for r in rows} >= EXPECTED_TABLES


def test_hypertables(conn: psycopg.Connection) -> None:
    rows = conn.execute(
        "SELECT hypertable_name FROM timescaledb_information.hypertables"
    ).fetchall()
    assert {r[0] for r in rows} == EXPECTED_HYPERTABLES


def test_seed_matches_fleet_config(conn: psycopg.Connection) -> None:
    fleet = load_fleet_config(get_settings().fleet_config)
    machines = {r[0] for r in conn.execute("SELECT id FROM machines").fetchall()}
    assert machines == {m.id for m in fleet.machines}
    n_parts = conn.execute("SELECT count(*) FROM spare_parts").fetchone()
    assert n_parts is not None and n_parts[0] == len(fleet.spare_parts)
    # chaque machine a un planning futur avec au moins un créneau d'arrêt
    rows = conn.execute(
        "SELECT machine_id FROM production_schedule "
        "WHERE end_time > now() AND status = 'idle' GROUP BY machine_id"
    ).fetchall()
    assert {r[0] for r in rows} == machines


def test_telemetry_rejects_duplicates(conn: psycopg.Connection) -> None:
    with conn.transaction(force_rollback=True):
        insert = (
            "INSERT INTO telemetry (time, machine_id, vibration_rms) "
            "VALUES ('2020-01-01T00:00:30Z', 'PUMP-01', 2.3) ON CONFLICT DO NOTHING"
        )
        assert conn.execute(insert).rowcount == 1
        assert conn.execute(insert).rowcount == 0


def test_mqtt_roundtrip() -> None:
    settings = get_settings()
    topic = f"factory/site1/L1/PUMP-01/telemetry/test-{uuid.uuid4().hex[:8]}"
    payload = {"machine_id": "PUMP-01", "timestamp": "2026-12-05T09:21:00Z", "vibration_rms": 2.31}
    received: list[dict[str, object]] = []
    subscribed, got_message = threading.Event(), threading.Event()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.on_subscribe = lambda *args: subscribed.set()

    def on_message(_c: mqtt.Client, _u: object, msg: mqtt.MQTTMessage) -> None:
        received.append(json.loads(msg.payload))
        got_message.set()

    client.on_message = on_message
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=10)
    client.loop_start()
    try:
        client.subscribe(topic, qos=1)
        assert subscribed.wait(5), "abonnement MQTT non confirmé"
        client.publish(topic, json.dumps(payload), qos=1)
        assert got_message.wait(5), "message MQTT non reçu"
    finally:
        client.loop_stop()
        client.disconnect()
    assert received == [payload]
