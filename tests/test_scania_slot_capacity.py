"""Approval reserves workshop capacity atomically across separate proposals."""

from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

from scania.workflow import Store


def test_overlapping_approvals_respect_capacity(tmp_path, monkeypatch):
    monkeypatch.setenv("SCANIA_WORKSHOP_BAYS", "1")
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)
    start = now + timedelta(days=1)
    slot = {"start": start.isoformat(), "end": (start + timedelta(hours=1)).isoformat()}
    keys = [
        store.save(
            {
                "vehicle_id": vehicle,
                "action": "INSPECTION_REVIEW",
                "plan": {"slot": slot},
                "status": "PENDING_HUMAN_APPROVAL",
            }
        )["draft_id"]
        for vehicle in (1, 2)
    ]

    def approve(key):
        try:
            return store.approve(key, "HUMAN", now)
        except ValueError as exc:
            return str(exc)

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(approve, keys))
    assert sum(isinstance(result, dict) for result in results) == 1
    assert "Inspection slot capacity reached" in results
    winner = next(key for key in keys if store.get(key)["work_order"])
    assert store.approve(winner, "HUMAN", now)["draft_id"] == winner
