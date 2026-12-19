from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta

import pytest

from scania.workflow import Constraints, Slot, Store, plan


def proposal(now, offset=1, step=69.8):
    start = now + timedelta(days=offset)
    return {
        "vehicle_id": 29151,
        "observation_step": step,
        "action": "INSPECTION_REVIEW",
        "status": "PENDING_HUMAN_APPROVAL",
        "plan": {
            "slot": {
                "start": start.isoformat(),
                "end": (start + timedelta(hours=1)).isoformat(),
            }
        },
    }


def test_inspection_duration():
    now = datetime.now(UTC)
    start = now + timedelta(days=1)
    end = start + timedelta(days=9)

    result = plan(
        {
            "constraints": Constraints(
                slots=[Slot(start=start, end=end)],
                inspection_minutes=60,
                deadline=end,
            ),
            "now": now,
            "decision": {"action": "INSPECTION_REVIEW"},
            "trace": [],
        }
    )

    slot = result["plan"]["slot"]
    assert datetime.fromisoformat(slot["end"]) - datetime.fromisoformat(slot["start"]) == timedelta(
        hours=1
    )


def test_manual_and_automatic_reuse_same_inspection(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)

    first = store.save(proposal(now, offset=1))
    second = store.save(proposal(now, offset=2))

    assert first["draft_id"] == second["draft_id"]
    assert len(store.all()) == 1

    order = store.approve(first["draft_id"], "HUMAN", now)
    replay = store.save(proposal(now, offset=3))

    assert replay["draft_id"] == first["draft_id"]
    assert replay["status"] == "APPROVED"
    assert replay["order_id"] == order["id"]

    newer = store.save(proposal(now, step=70.8))
    assert newer["draft_id"] != first["draft_id"]


def test_concurrent_proposals_are_unique(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)

    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(
            pool.map(
                lambda offset: store.save(proposal(now, offset)),
                range(1, 9),
            )
        )

    assert len({item["draft_id"] for item in results}) == 1
    assert len(store.all()) == 1


def test_existing_duplicate_cannot_create_second_order(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)

    first = store.save(proposal(now))
    duplicate = proposal(now, offset=3)

    # Reproduce a historical duplicate created before the fix.
    import json
    from contextlib import closing

    with closing(store.connect()) as conn, conn:
        conn.execute(
            "INSERT INTO drafts VALUES (?, ?)",
            ("historical-duplicate", json.dumps(duplicate)),
        )

    store.approve(first["draft_id"], "HUMAN", now)

    with pytest.raises(ValueError, match="Inspection already approved"):
        store.approve("historical-duplicate", "HUMAN", now)

    assert store.get("historical-duplicate")["work_order"] is None


def test_expired_pending_slot_can_be_rescheduled(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)
    expired = store.save(proposal(now, offset=-1))
    replacement = store.save(proposal(now, offset=2))
    assert expired["draft_id"] != replacement["draft_id"]
    assert replacement["status"] == "PENDING_HUMAN_APPROVAL"


def test_unscheduled_inspection_can_receive_slot(tmp_path):
    store = Store(tmp_path / "orders.db")
    now = datetime.now(UTC)
    pending = proposal(now)
    pending["plan"]["slot"] = None
    first = store.save(pending)
    scheduled = store.save(proposal(now))
    assert first["draft_id"] != scheduled["draft_id"]
    assert scheduled["plan"]["slot"] is not None
