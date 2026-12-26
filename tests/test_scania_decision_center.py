"""Tests for the read-only Maintenance Decision Center."""

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta

import pytest
from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import bundle

AGENT_TOKEN = "unit-test-agent"
HUMAN_TOKEN = "unit-test-approver"
HUMAN_HEADERS = {"x-write-token": HUMAN_TOKEN}
BASE = "/decision-center/decisions"


@pytest.fixture
def case(tmp_path, monkeypatch):
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", AGENT_TOKEN)
    digest = hashlib.sha256(HUMAN_TOKEN.encode()).hexdigest()
    monkeypatch.setenv("SCANIA_APPROVERS", f"TEST_APPROVER={digest}")

    db = tmp_path / "orders.db"
    app = create_app(bundle(0.5), "unit-test", db)

    with TestClient(app) as client:
        store = app.state.store
        start = datetime.now(UTC) + timedelta(days=2)
        slot = {
            "start": start.isoformat(),
            "end": (start + timedelta(hours=2)).isoformat(),
        }

        def add(vehicle, step, priority):
            payload = {
                "vehicle_id": vehicle,
                "observation_step": step,
                "action": "INSPECTION_REVIEW",
                "priority": {"level": priority},
                "risk_score": 0.72,
                "risk_within_48_steps": 0.72,
                "threshold": 0.5,
                "model_name": "UNIT_TEST_ONLY",
                "model_version": "fixture",
                "plan": {"slot": slot},
                "status": "PENDING_HUMAN_APPROVAL",
            }
            return store.save(payload)["draft_id"]

        # Newest step first: a newer readout would close the older pending proposal.
        first = add(10, 3, "HIGH")
        second = add(20, 2, "NORMAL")
        third = add(10, 1, "NORMAL")

        store.approve(second, "TEST_APPROVER", datetime.now(UTC))

        yield (
            client,
            db,
            {
                "first": first,
                "second": second,
                "third": third,
            },
        )


def test_history_requires_human_authorization(case):
    client, _, _ = case

    assert client.get(BASE).status_code == 403
    assert client.get(BASE, headers={"x-write-token": "invalid"}).status_code == 403
    assert client.get(BASE, headers={"x-write-token": AGENT_TOKEN}).status_code == 403

    response = client.get(BASE, headers=HUMAN_HEADERS)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"


def test_history_lists_existing_decisions(case):
    client, _, _ = case

    response = client.get(BASE, headers=HUMAN_HEADERS)
    assert response.status_code == 200

    data = response.json()
    assert data["total"] == 3
    assert len(data["items"]) == 3
    assert data["model_status"] == "RESEARCH_ONLY"

    statuses = {item["status"] for item in data["items"]}
    assert statuses == {"APPROVED", "PENDING_HUMAN_APPROVAL"}

    assert all(item["score_type"] == "RISK_SCORE_NOT_PROBABILITY" for item in data["items"])


def test_filters_vehicle_and_status(case):
    client, _, _ = case

    response = client.get(
        BASE,
        params={"vehicle_id": 10},
        headers=HUMAN_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 2
    assert all(item["vehicle_id"] == 10 for item in response.json()["items"])

    response = client.get(
        BASE,
        params={"status": "APPROVED"},
        headers=HUMAN_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 1
    assert response.json()["items"][0]["approver"] == "TEST_APPROVER"

    response = client.get(
        BASE,
        params={"vehicle_id": 10, "status": "APPROVED"},
        headers=HUMAN_HEADERS,
    )
    assert response.status_code == 200
    assert response.json()["total"] == 0
    assert response.json()["items"] == []


def test_pagination(case):
    client, _, _ = case

    ids = []
    for offset in range(3):
        response = client.get(
            BASE,
            params={"limit": 1, "offset": offset},
            headers=HUMAN_HEADERS,
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total"] == 3
        assert len(data["items"]) == 1
        ids.append(data["items"][0]["draft_id"])

    assert len(set(ids)) == 3


@pytest.mark.parametrize(
    "params",
    [
        {"limit": 0},
        {"limit": 101},
        {"offset": -1},
        {"vehicle_id": -1},
        {"status": "INVALID"},
    ],
)
def test_invalid_filters_are_rejected(case, params):
    client, _, _ = case
    response = client.get(BASE, params=params, headers=HUMAN_HEADERS)
    assert response.status_code == 422


def test_details_show_approved_work_order(case):
    client, _, keys = case

    response = client.get(
        f"{BASE}/{keys['second']}",
        headers=HUMAN_HEADERS,
    )

    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"

    data = response.json()
    assert data["draft_id"] == keys["second"]
    assert data["work_order"]["status"] == "OPEN"
    assert data["work_order"]["approver"] == "TEST_APPROVER"

    pending = client.get(
        f"{BASE}/{keys['first']}",
        headers=HUMAN_HEADERS,
    )
    assert pending.status_code == 200
    assert pending.json()["work_order"] is None


def test_details_refuse_unauthorized_requests(case):
    client, _, keys = case

    assert client.get(f"{BASE}/{keys['first']}").status_code == 403
    assert (
        client.get(
            f"{BASE}/{keys['first']}",
            headers={"x-write-token": AGENT_TOKEN},
        ).status_code
        == 403
    )


def test_unknown_decisions_return_404(case):
    client, _, _ = case

    for key in ("invalid", "0" * 64):
        response = client.get(
            f"{BASE}/{key}",
            headers=HUMAN_HEADERS,
        )
        assert response.status_code == 404


def test_reading_does_not_create_orders(case):
    client, db, keys = case

    with sqlite3.connect(db) as conn:
        before = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        drafts_before = conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0]

    client.get(BASE, headers=HUMAN_HEADERS)
    client.get(
        f"{BASE}/{keys['first']}",
        headers=HUMAN_HEADERS,
    )

    with sqlite3.connect(db) as conn:
        after = conn.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
        drafts_after = conn.execute("SELECT COUNT(*) FROM drafts").fetchone()[0]

    assert before == after == 1
    assert drafts_before == drafts_after == 3


def test_rejection_cancellation_and_registry_filters(case):
    client, _, keys = case
    assert client.post(f"/gmao-mock/drafts/{keys['first']}/reject").status_code == 403
    assert (
        client.post(f"/gmao-mock/drafts/{keys['first']}/reject", headers=HUMAN_HEADERS).status_code
        == 200
    )
    assert (
        client.post(
            f"/gmao-mock/drafts/{keys['third']}/cancel",
            headers={"x-write-token": AGENT_TOKEN},
        ).status_code
        == 200
    )
    assert (
        client.post(
            f"/gmao-mock/drafts/{keys['second']}/cancel",
            headers={"x-write-token": AGENT_TOKEN},
        ).status_code
        == 409
    )
    for status in ("REJECTED", "CANCELLED", "APPROVED"):
        response = client.get(
            "/decision-center/decisions", params={"status": status}, headers=HUMAN_HEADERS
        )
        assert response.status_code == 200
        assert response.json()["total"] == 1
    response = client.get("/gmao-mock/drafts", headers={"x-write-token": AGENT_TOKEN})
    assert response.status_code == 200
    assert len(response.json()["items"]) == 3
