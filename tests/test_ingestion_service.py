"""Test d'intégration : MQTT → service d'ingestion (conteneur) → TimescaleDB.

Publie quelques messages marqués (horodatage courant, après tout l'historique déjà en base),
vérifie leur traitement, puis supprime ce qu'il a écrit.
"""

from __future__ import annotations

import json
import time
import uuid
from collections.abc import Iterator
from datetime import UTC, datetime, timedelta
from typing import Any

import paho.mqtt.client as mqtt
import psycopg
import pytest

from common.settings import get_settings

pytestmark = pytest.mark.integration

MACHINE = "PUMP-02"
TOPIC = f"factory/site1/L2/{MACHINE}/telemetry"


@pytest.fixture(scope="module")
def conn() -> Iterator[psycopg.Connection]:
    with psycopg.connect(get_settings().postgres_dsn, autocommit=True) as c:
        yield c


def _publish(messages: list[tuple[str, str]]) -> None:
    settings = get_settings()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=10)
    client.loop_start()
    try:
        for topic, payload in messages:
            client.publish(topic, payload, qos=1).wait_for_publish(timeout=5)
    finally:
        client.loop_stop()
        client.disconnect()


def _body(ts: datetime, marker: str, **overrides: Any) -> str:
    body: dict[str, Any] = {
        "machine_id": MACHINE,
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "vibration_rms": 1.95,
        "vib_1x": 1.2,
        "vib_hf": 0.7,
        "temperature_c": 62.0,
        "current_a": 12.1,
        "rpm": 1475.0,
        "test_marker": marker,  # champ inconnu : ignoré par l'ingestion
    }
    body.update(overrides)
    return json.dumps(body)


def test_service_ingests_validates_and_rejects(conn: psycopg.Connection) -> None:
    marker = uuid.uuid4().hex
    last = conn.execute(
        "SELECT coalesce(max(time), now() - interval '1 hour') FROM telemetry "
        "WHERE machine_id = %s",
        (MACHINE,),
    ).fetchone()
    assert last is not None
    base = max(last[0], datetime.now(UTC) - timedelta(minutes=3)).replace(microsecond=0)
    t1, t2 = base + timedelta(seconds=1), base + timedelta(seconds=2)
    messages = [
        (TOPIC, _body(t1, marker)),
        (TOPIC, _body(t1, marker)),  # doublon
        (TOPIC, _body(t2, marker, temperature_c=900.0)),  # valeur impossible
        (TOPIC, '{"pas du json": ' + marker),  # illisible
        (TOPIC, _body(base + timedelta(days=3), marker)),  # horodatage dans le futur
    ]
    try:
        _publish(messages)
        deadline = time.monotonic() + 15
        rows: list[Any] = []
        while time.monotonic() < deadline:
            rows = conn.execute(
                "SELECT time, temperature_c FROM telemetry WHERE machine_id = %s "
                "AND time IN (%s, %s) ORDER BY time",
                (MACHINE, t1, t2),
            ).fetchall()
            rejects = conn.execute(
                "SELECT reason FROM ingestion_rejects WHERE payload LIKE %s ORDER BY reason",
                (f"%{marker}%",),
            ).fetchall()
            if len(rows) == 2 and len(rejects) == 3:
                break
            time.sleep(0.5)
        assert [r[0] for r in rows] == [t1, t2]  # doublon ignoré : une seule ligne à t1
        assert rows[0][1] == 62.0
        assert rows[1][1] is None  # valeur impossible remplacée par NULL
        assert [r[0] for r in rejects] == ["clock_future", "malformed_json", "out_of_bounds"]
    finally:
        conn.execute(
            "DELETE FROM telemetry WHERE machine_id = %s AND time IN (%s, %s)", (MACHINE, t1, t2)
        )
        conn.execute("DELETE FROM ingestion_rejects WHERE payload LIKE %s", (f"%{marker}%",))
