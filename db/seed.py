"""Charge les données de référence depuis ``config/fleet.yaml`` (idempotent).

Usage : ``uv run python -m db.seed``
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime

import psycopg

from common.config import FleetConfig, load_fleet_config
from common.settings import get_settings
from db.schedule import build_schedule

log = logging.getLogger(__name__)


def seed(conn: psycopg.Connection, fleet: FleetConfig) -> None:
    """Upsert machines et pièces, puis régénère le planning à partir d'aujourd'hui."""
    today = datetime.now(UTC).date()
    with conn.cursor() as cur:
        for m in fleet.machines:
            cur.execute(
                """
                INSERT INTO machines (id, type, site, line, criticality, install_date)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (id) DO UPDATE SET
                    type = EXCLUDED.type, site = EXCLUDED.site, line = EXCLUDED.line,
                    criticality = EXCLUDED.criticality, install_date = EXCLUDED.install_date
                """,
                (m.id, m.type, fleet.site, m.line, m.criticality, m.install_date),
            )
        for p in fleet.spare_parts:
            cur.execute(
                """
                INSERT INTO spare_parts
                    (part_id, name, machine_type, failure_modes, stock_qty, lead_time_days)
                VALUES (%s, %s, %s, %s, %s, %s)
                ON CONFLICT (part_id) DO UPDATE SET
                    name = EXCLUDED.name, machine_type = EXCLUDED.machine_type,
                    failure_modes = EXCLUDED.failure_modes, stock_qty = EXCLUDED.stock_qty,
                    lead_time_days = EXCLUDED.lead_time_days
                """,
                (
                    p.part_id,
                    p.name,
                    p.machine_type,
                    list(p.failure_modes),
                    p.stock_qty,
                    p.lead_time_days,
                ),
            )
        # Le planning futur est régénéré ; les créneaux 'maintenance' posés par l'agent sont gardés.
        cur.execute(
            "DELETE FROM production_schedule WHERE end_time > %s AND status <> 'maintenance'",
            (datetime.combine(today, datetime.min.time(), tzinfo=UTC),),
        )
        n_slots = 0
        for m in fleet.machines:
            slots = build_schedule(fleet.lines[m.line], today, fleet.schedule.horizon_days)
            cur.executemany(
                "INSERT INTO production_schedule (machine_id, start_time, end_time, status) "
                "VALUES (%s, %s, %s, %s)",
                [(m.id, s.start, s.end, s.status) for s in slots],
            )
            n_slots += len(slots)
    conn.commit()
    log.info(
        "Seed : %d machines, %d pièces, %d créneaux de planning",
        len(fleet.machines),
        len(fleet.spare_parts),
        n_slots,
    )


def main() -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    settings = get_settings()
    fleet = load_fleet_config(settings.fleet_config)
    with psycopg.connect(settings.postgres_dsn) as conn:
        seed(conn, fleet)


if __name__ == "__main__":
    main()
