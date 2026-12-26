"""Refusal of a proposal: human right, author and date kept, no order, reachable from /ui."""

import hashlib
import sqlite3
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import REQ, bundle

STATIC = Path(__file__).resolve().parents[1] / "scania" / "static"
AGENT = {"x-write-token": "agent-test-token"}
HUMAN = {"x-write-token": "approver-test-token"}


def test_refusal_keeps_author_and_date_and_never_creates_an_order(tmp_path, monkeypatch):
    digest = hashlib.sha256(b"approver-test-token").hexdigest()
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", "agent-test-token")
    monkeypatch.setenv("SCANIA_APPROVERS", f"DEMO_APPROVER={digest}")
    monkeypatch.delenv("POSTGRES_PASSWORD", raising=False)
    start = datetime.now(UTC) + timedelta(days=1)
    slot = {"start": start.isoformat(), "end": (start + timedelta(hours=2)).isoformat()}
    deadline = (start + timedelta(days=1)).isoformat()
    body = {**REQ, "constraints": {"slots": [slot], "deadline": deadline}}
    with TestClient(create_app(bundle(0.5), "test", tmp_path / "orders.db")) as c:
        key = c.post("/agent/proposals", json=body, headers=AGENT).json()["proposal"]["draft_id"]
        url = f"/gmao-mock/drafts/{key}"
        assert c.post(f"{url}/reject", headers=AGENT).status_code == 403
        closed = c.post(f"{url}/reject", headers=HUMAN).json()
        assert closed["status"] == "REJECTED" and closed["closed_by"] == "DEMO_APPROVER"
        assert datetime.fromisoformat(closed["closed_at"]).tzinfo is not None
        # Repeated refusal keeps the first decision; approval and re-proposal cannot reopen it.
        assert c.post(f"{url}/reject", headers=HUMAN).json()["closed_at"] == closed["closed_at"]
        assert c.post(f"{url}/approve", json={}, headers=HUMAN).status_code == 409
        again = c.post("/agent/proposals", json=body, headers=AGENT).json()["proposal"]
        assert (again["draft_id"], again["status"]) == (key, "REJECTED")
        item = c.get("/decision-center/decisions", headers=HUMAN).json()["items"][0]
        assert item["status"] == "REJECTED" and item["slot"]["start"]
    with sqlite3.connect(tmp_path / "orders.db") as db:
        assert db.execute("SELECT count(*) FROM orders").fetchone()[0] == 0


def test_page_offers_a_confirmed_refusal_and_never_shows_a_closed_proposal_as_pending():
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert 'id="btn-reject" class="btn btn-danger btn-block" disabled' in html
    assert 'id="reject-confirm"' in html and "Confirmer le refus" in html
    assert 'CLOSED[draft.status] || "En attente de validation"' in js
    assert 'EXPIRED: "Expirée"' in js
