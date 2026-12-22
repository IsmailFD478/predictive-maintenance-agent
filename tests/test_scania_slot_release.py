"""A closed proposal releases its workshop slot; an open or approved one keeps it."""

from datetime import UTC, datetime, timedelta

import psycopg
import pytest

from common.settings import get_settings
from scania.agent_service import booked_slots
from scania.workflow import CLOSED_STATUSES


class Recorder:
    def execute(self, query, params):
        self.query, self.params = query, params
        return self

    def fetchall(self):
        return []


def test_closed_statuses_are_excluded_from_booked_slots():
    conn = Recorder()
    assert booked_slots(conn) == []
    assert "status <> ALL(%s)" in conn.query
    assert set(conn.params[0]) == CLOSED_STATUSES == {"REJECTED", "CANCELLED", "EXPIRED"}


@pytest.mark.integration
def test_only_open_and_approved_proposals_hold_a_slot():
    start = datetime.now(UTC).replace(microsecond=0) + timedelta(days=400)
    statuses = ["PENDING_HUMAN_APPROVAL", "APPROVED", *sorted(CLOSED_STATUSES)]
    with psycopg.connect(get_settings().postgres_dsn) as conn:
        for i, status in enumerate(statuses):
            slot = start + timedelta(hours=i)
            conn.execute(
                "INSERT INTO scania_proposals (draft_id, vehicle_id, time_step, action, priority, "
                "risk_score, slot_start, slot_end, plan_status, status) "
                "VALUES (%s, 990002, 1, 'INSPECTION_REVIEW', 'NORMAL', 0, %s, %s, 'TEST', %s)",
                (f"test-slot-{status}", slot, slot + timedelta(hours=1), status),
            )
        held = [s for s in booked_slots(conn) if s >= start]
        conn.rollback()
    assert sorted(held) == [start, start + timedelta(hours=1)]
