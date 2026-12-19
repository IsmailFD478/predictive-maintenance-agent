"""Lifecycle and authorization of mock GMAO decisions."""

from datetime import UTC, datetime, timedelta

import pytest

from scania.decision_center import list_decisions
from scania.workflow import Store


def _draft(store, vehicle=77, action="INSPECTION_REVIEW", start=None):
    now = datetime.now(UTC)
    start = start or now + timedelta(days=1)
    return store.save(
        {
            "vehicle_id": vehicle,
            "observation_step": 5.0,
            "action": action,
            "priority": {"level": "NORMAL"},
            "risk_score": 0.7,
            "plan": {
                "slot": {
                    "start": start.isoformat(),
                    "end": (start + timedelta(hours=1)).isoformat(),
                }
            },
            "status": "PENDING_HUMAN_APPROVAL",
        }
    )["draft_id"]


def test_stale_and_expired_proposals_cannot_be_approved(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)
    stale = _draft(store)
    with pytest.raises(ValueError, match="obsolete"):
        store.approve(stale, "HUMAN", now, latest_step=6.0)
    assert store.get(stale)["work_order"] is None
    expired = _draft(store, vehicle=78, start=now - timedelta(hours=2))
    with pytest.raises(ValueError, match="expired"):
        store.approve(expired, "HUMAN", now)
    assert store.get(expired)["draft"]["status"] == "EXPIRED"


def test_registry_reconciliation_expires_unapproved_slot(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)
    key = _draft(store, start=now - timedelta(hours=2))
    items = store.all(now)
    assert len(items) == 1
    assert items[0]["draft_id"] == key
    assert items[0]["draft"]["status"] == "EXPIRED"


def test_non_intervention_statuses_need_no_approval(tmp_path):
    store = Store(tmp_path / "orders.db")
    for index, action in enumerate(("MONITOR", "DATA_REVIEW"), start=1):
        key = _draft(store, vehicle=index, action=action)
        assert store.get(key)["work_order"] is None
        result = list_decisions(store, status=action)
        assert result["total"] == 1
        assert result["items"][0]["status"] == action
