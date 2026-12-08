"""Tests de la génération du planning de production."""

from __future__ import annotations

from datetime import date, time, timedelta

from common.config import LineSchedule
from db.schedule import build_schedule

MONDAY = date(2026, 12, 7)
LINE = LineSchedule(working_days=[0, 1, 2, 3, 4], shift_start=time(6), shift_end=time(22))


def test_slots_are_contiguous_and_cover_horizon() -> None:
    slots = build_schedule(LINE, MONDAY, 14)
    assert slots[0].start.date() == MONDAY
    assert slots[-1].end.date() == MONDAY + timedelta(days=14)
    for prev, nxt in zip(slots, slots[1:], strict=False):
        assert prev.end == nxt.start
        assert prev.status != nxt.status, "les créneaux de même statut doivent être fusionnés"


def test_weekday_has_one_production_shift() -> None:
    slots = build_schedule(LINE, MONDAY, 1)
    assert [s.status for s in slots] == ["idle", "planned", "idle"]
    assert slots[1].start.time() == time(6)
    assert slots[1].end.time() == time(22)


def test_weekend_is_merged_into_one_idle_window() -> None:
    slots = build_schedule(LINE, MONDAY, 7)
    weekend = [s for s in slots if s.status == "idle" and s.start.weekday() == 4]
    assert len(weekend) == 1
    # vendredi 22:00 → lundi 00:00 (fin de l'horizon) = 50 h d'arrêt continu
    assert weekend[0].end - weekend[0].start == timedelta(hours=50)


def test_planned_hours_per_week() -> None:
    slots = build_schedule(LINE, MONDAY, 7)
    planned = sum((s.end - s.start for s in slots if s.status == "planned"), timedelta())
    assert planned == timedelta(hours=5 * 16)
