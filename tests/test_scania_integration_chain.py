"""Chaîne SCANIA de bout en bout sur la stack démarrée (``make up``) :
MQTT → ingestion → score C1 + SHAP → agent → GMAO simulée.

Un véhicule de test (identifiant hors des données) rejoue les relevés du véhicule de
démonstration 29151, qui dépasse le seuil au dernier relevé. Les lignes de test sont
supprimées à la fin (la GMAO simulée garde son brouillon : elle ne supprime jamais rien).
"""

import json
import os
import time
import urllib.request
from pathlib import Path

import paho.mqtt.client as mqtt
import psycopg
import pytest

from common.settings import get_settings
from ingestion.scania_validate import readout_payload, topic_for

pytestmark = pytest.mark.integration

TEST_VEHICLE = 990_001
SOURCE = Path("data/processed/scania-demo/vehicles/29151.json")
API = f"http://127.0.0.1:{os.environ.get('SCANIA_API_PORT', '8002')}"


def wait_for(fn, timeout=90, every=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        value = fn()
        if value:
            return value
        time.sleep(every)
    raise AssertionError("délai dépassé")


@pytest.fixture
def conn():
    if not SOURCE.exists():
        pytest.skip("jeu de démonstration SCANIA absent")
    with psycopg.connect(get_settings().postgres_dsn, autocommit=True) as c:
        cleanup(c)
        yield c
        cleanup(c)


def cleanup(c):
    for table in ("scania_readouts", "scania_risk", "scania_proposals", "scania_vehicles"):
        c.execute(f"DELETE FROM {table} WHERE vehicle_id = %s", (TEST_VEHICLE,))  # noqa: S608
    c.execute("DELETE FROM notifications WHERE subject LIKE %s", (f"%{TEST_VEHICLE}%",))


def test_readouts_flow_to_scores_explanations_and_a_proposal(conn):
    observations = json.loads(SOURCE.read_text())["observations"]
    settings = get_settings()
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id="test-scania-chain")
    client.connect(settings.mqtt_host, settings.mqtt_port)
    client.loop_start()
    for o in observations:
        payload = readout_payload(TEST_VEHICLE, o["time_step"], o["values"])
        client.publish(topic_for(TEST_VEHICLE), payload, qos=1).wait_for_publish(10)
    client.loop_stop()
    client.disconnect()

    n = len(observations)
    wait_for(
        lambda: (
            conn.execute(
                "SELECT count(*) FROM scania_risk WHERE vehicle_id = %s", (TEST_VEHICLE,)
            ).fetchone()[0]
            == n
        )
    )
    score, alert, factors = conn.execute(
        "SELECT risk_score, alert, factors FROM scania_risk WHERE vehicle_id = %s "
        "ORDER BY time_step DESC LIMIT 1",
        (TEST_VEHICLE,),
    ).fetchone()

    # Même score que l'API sur le même historique (même fonction, même modèle).
    body = json.dumps({"vehicle_id": TEST_VEHICLE, "observations": observations}).encode()
    req = urllib.request.Request(
        API + "/predict", body, headers={"Content-Type": "application/json"}
    )
    api = json.loads(urllib.request.urlopen(req, timeout=30).read())
    assert score == pytest.approx(api["risk_score"], abs=1e-12)
    assert alert is True and factors and factors[0]["contribution"] != 0

    # L'agent propose une inspection, en attente de validation humaine.
    action, status, trace = wait_for(
        lambda: conn.execute(
            "SELECT action, status, trace FROM scania_proposals WHERE vehicle_id = %s",
            (TEST_VEHICLE,),
        ).fetchone()
    )
    assert action == "INSPECTION_REVIEW" and status == "PENDING_HUMAN_APPROVAL"
    assert trace[:3] == ["evaluate_risk", "explain_risk", "set_priority"]
    assert (
        conn.execute(
            "SELECT count(*) FROM notifications WHERE subject LIKE %s", (f"%{TEST_VEHICLE}%",)
        ).fetchone()[0]
        >= 1
    )
