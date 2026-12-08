"""Génération du planning de production à partir de la configuration des lignes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from typing import Literal

from common.config import LineSchedule

Status = Literal["planned", "idle", "maintenance"]


@dataclass(frozen=True)
class Slot:
    """Créneau de planning [start, end) pour une machine."""

    start: datetime
    end: datetime
    status: Status


def build_schedule(line: LineSchedule, start_day: date, horizon_days: int) -> list[Slot]:
    """Construit les créneaux production / arrêt sur ``horizon_days`` jours.

    Chaque jour ouvré donne : arrêt avant le poste, production pendant, arrêt après.
    Les jours non ouvrés sont à l'arrêt. Les créneaux d'arrêt consécutifs sont fusionnés,
    ce qui donne à l'agent des fenêtres d'intervention continues (ex. tout le week-end).
    """
    slots: list[Slot] = []
    for offset in range(horizon_days):
        day = start_day + timedelta(days=offset)
        day_start = datetime.combine(day, datetime.min.time(), tzinfo=UTC)
        day_end = day_start + timedelta(days=1)
        if day.weekday() in line.working_days:
            shift_start = datetime.combine(day, line.shift_start, tzinfo=UTC)
            shift_end = datetime.combine(day, line.shift_end, tzinfo=UTC)
            candidates = [
                Slot(day_start, shift_start, "idle"),
                Slot(shift_start, shift_end, "planned"),
                Slot(shift_end, day_end, "idle"),
            ]
        else:
            candidates = [Slot(day_start, day_end, "idle")]
        for slot in candidates:
            if slot.end <= slot.start:
                continue
            if slots and slots[-1].status == slot.status and slots[-1].end == slot.start:
                slots[-1] = Slot(slots[-1].start, slot.end, slot.status)
            else:
                slots.append(slot)
    return slots
