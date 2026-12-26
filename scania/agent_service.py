"""Agent de maintenance en service : alerte → proposition d'OT → validation humaine → suivi.

À chaque tour (``SCANIA_AGENT_INTERVAL_S`` secondes) :

1. **Déclenchement** : un véhicule dont le dernier score dépasse le seuil et qui n'a pas
   encore de proposition pour cet épisode d'alerte (une alerte sur données incomplètes
   devient une demande de revue des données, sans créneau).
2. **Proposition** : appelle l'API ``POST /agent/proposals`` (jeton de l'agent), qui
   recalcule le score, exécute le graphe LangGraph déterministe (évaluer, expliquer,
   prioriser, planifier, préparer) et enregistre le brouillon dans la GMAO simulée.
   Les créneaux viennent du calendrier de l'atelier (``config/scania/workshop.yaml``),
   sans ceux déjà pris par d'autres propositions ; la date limite suit la politique de
   l'atelier, jamais le modèle.
3. **Notification** : une ligne dans ``notifications`` (canal « journal », visible dans
   Grafana) et dans le journal du service.
4. **Suivi** : relit l'état des brouillons en attente ; quand une personne habilitée a
   validé l'OT dans ``/ui``, la copie de suivi et une notification sont mises à jour.

L'agent ne valide jamais lui-même : seul l'approbateur humain crée l'ordre de travail.

Usage : ``uv run python -m scania.agent_service [--once]`` (ou le service ``scania-agent``).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import threading
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import psycopg
import yaml
from psycopg.types.json import Jsonb

from common.settings import get_settings
from scania.workflow import CLOSED_STATUSES

log = logging.getLogger("scania.agent")

HEARTBEAT_FILE = Path("/tmp/scania-agent.alive")
WORKSHOP = Path("config/scania/workshop.yaml")
MAX_HISTORY = 500
HORIZON_DAYS = 14

# Dernier score de chaque véhicule, dernier score sous le seuil et proposition
# éventuelle déjà faite pendant cet épisode.
TRIGGERS = """
WITH latest AS (
  SELECT DISTINCT ON (vehicle_id) vehicle_id, time_step, alert, data_incomplete, risk_score
  FROM scania_risk ORDER BY vehicle_id, time_step DESC
), calm AS (
  SELECT r.vehicle_id, max(r.time_step) AS last_calm
  FROM scania_risk r JOIN latest l USING (vehicle_id)
  WHERE NOT r.alert
  GROUP BY r.vehicle_id
)
SELECT l.vehicle_id, l.time_step, l.risk_score
FROM latest l LEFT JOIN calm c USING (vehicle_id)
WHERE l.alert
  AND NOT EXISTS (
    SELECT 1 FROM scania_proposals p
    WHERE p.vehicle_id = l.vehicle_id AND p.time_step > coalesce(c.last_calm, -1)
  )
ORDER BY l.risk_score DESC
"""


@dataclass(frozen=True)
class Workshop:
    timezone: str
    inspection_minutes: int
    deadline_days: int
    opening_hours: dict[int, list[tuple[time, time]]]
    bays: int

    @classmethod
    def load(cls, path: Path = WORKSHOP) -> Workshop:
        raw = yaml.safe_load(path.read_text())
        hours = {
            int(day): [(time.fromisoformat(a), time.fromisoformat(b)) for a, b in spans]
            for day, spans in raw["opening_hours"].items()
        }
        for spans in hours.values():
            for a, b in spans:
                if b <= a:
                    raise ValueError("Opening span must end after it starts")
        return cls(
            raw["timezone"],
            int(raw["inspection_minutes"]),
            int(raw["deadline_days"]),
            hours,
            int(raw.get("bays", 1)),
        )


def workshop_slots(
    w: Workshop,
    now: datetime,
    booked: list[datetime],
    horizon_days: int = HORIZON_DAYS,
) -> list[dict[str, Any]]:
    """Créneaux d'inspection libres de l'atelier entre ``now`` et ``now + horizon``.

    Chaque plage d'ouverture est découpée en créneaux de ``inspection_minutes`` ; un créneau
    est indisponible quand ``bays`` propositions y sont déjà placées.
    """
    tz = ZoneInfo(w.timezone)
    step = timedelta(minutes=w.inspection_minutes)
    taken: dict[datetime, int] = {}
    for start in booked:
        key = start.astimezone(UTC)
        taken[key] = taken.get(key, 0) + 1
    local_now = now.astimezone(tz)
    slots = []
    for offset in range(horizon_days + 1):
        day: date = local_now.date() + timedelta(days=offset)
        for a, b in w.opening_hours.get(day.weekday(), []):
            start = datetime.combine(day, a, tzinfo=tz)
            end_of_span = datetime.combine(day, b, tzinfo=tz)
            while start + step <= end_of_span:
                if start > now:
                    used = taken.get(start.astimezone(UTC), 0)
                    slots.append(
                        {
                            "start": start.isoformat(),
                            "end": (start + step).isoformat(),
                            "available": used < w.bays,
                        }
                    )
                start += step
    return slots


def constraints(w: Workshop, now: datetime, booked: list[datetime]) -> dict[str, Any]:
    """Contraintes envoyées à l'agent : calendrier de l'atelier et date limite de la politique."""
    return {
        "slots": workshop_slots(w, now, booked),
        "inspection_minutes": w.inspection_minutes,
        "deadline": (now + timedelta(days=w.deadline_days)).isoformat(),
        "planning_source": "WORKSHOP_CALENDAR",
    }


class Gmao:
    """Client HTTP minimal de l'API (proposition et lecture des brouillons)."""

    def __init__(self, base_url: str, token: str) -> None:
        self.base_url = base_url.rstrip("/")
        self.token = token

    def _call(self, method: str, path: str, body: dict | None = None) -> dict:
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            self.base_url + path,
            data=data,
            method=method,
            headers={"Content-Type": "application/json", "X-Write-Token": self.token},
        )
        with urllib.request.urlopen(req, timeout=30) as resp:  # noqa: S310 (URL de config)
            return json.loads(resp.read())

    def propose(self, payload: dict) -> dict:
        return self._call("POST", "/agent/proposals", payload)

    def draft(self, key: str) -> dict:
        return self._call("GET", f"/gmao-mock/drafts/{key}")

    def drafts(self) -> list[dict]:
        return self._call("GET", "/gmao-mock/drafts")["items"]


def notify(conn: psycopg.Connection, subject: str, message: str, ref: str | None) -> None:
    conn.execute(
        "INSERT INTO notifications (channel, subject, message, ref) VALUES (%s, %s, %s, %s)",
        ("journal", subject, message, ref),
    )
    log.info("[notification] %s — %s", subject, message)


def history(conn: psycopg.Connection, vehicle_id: int, time_step: float) -> list[dict]:
    rows = conn.execute(
        "SELECT time_step, sensor_values FROM scania_readouts "
        "WHERE vehicle_id = %s AND time_step <= %s ORDER BY time_step DESC LIMIT %s",
        (vehicle_id, time_step, MAX_HISTORY),
    ).fetchall()
    return [{"time_step": t, "values": v} for t, v in reversed(rows)]


def booked_slots(conn: psycopg.Connection) -> list[datetime]:
    """Créneaux futurs encore réservés : une proposition close libère le sien."""
    rows = conn.execute(
        "SELECT slot_start FROM scania_proposals WHERE slot_start IS NOT NULL "
        "AND slot_start > now() AND status <> ALL(%s)",
        (sorted(CLOSED_STATUSES),),
    ).fetchall()
    return [r[0] for r in rows]


def propose(conn: psycopg.Connection, gmao: Gmao, w: Workshop, now: datetime) -> int:
    """Une proposition par véhicule en alerte sans proposition pour l'épisode en cours."""
    made = 0
    for vehicle_id, time_step, _risk in conn.execute(TRIGGERS).fetchall():
        payload = {
            "vehicle_id": int(vehicle_id),
            "observations": history(conn, int(vehicle_id), float(time_step)),
            "constraints": constraints(w, now, booked_slots(conn)),
        }
        result = gmao.propose(payload)
        p = result["proposal"]
        slot = p["plan"]["slot"] or {}
        with conn.transaction():
            conn.execute(
                "INSERT INTO scania_proposals (draft_id, vehicle_id, time_step, action, priority, "
                "risk_score, slot_start, slot_end, plan_status, status, diagnosis, trace) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT (draft_id) DO NOTHING",
                (
                    p["draft_id"],
                    vehicle_id,
                    p["observation_step"],
                    p["action"],
                    p["priority"]["level"],
                    p["risk_score"],
                    slot.get("start"),
                    slot.get("end"),
                    p["plan"]["status"],
                    p["status"],
                    Jsonb(p["diagnosis"]),
                    Jsonb(result["trace"]),
                ),
            )
            when = f"créneau {slot['start']}" if slot else "créneau à fixer par un humain"
            notify(
                conn,
                f"Véhicule {vehicle_id} : {p['action']} (priorité {p['priority']['level']})",
                f"Score {p['risk_score']:.3f} (seuil {p['threshold']:.3f}, non calibré) ; "
                f"{when} ; validation humaine requise. "
                f"Signaux : {p['diagnosis'].get('summary', 'non disponibles')}",
                p["draft_id"],
            )
        made += 1
    return made


def sync(conn: psycopg.Connection, gmao: Gmao) -> int:
    """Reconcile manual and automatic GMAO decisions into TimescaleDB."""
    updated = 0
    for state in gmao.drafts():
        key = state["draft_id"]
        draft = state["draft"]
        order = state.get("work_order")
        status = "APPROVED" if order else draft.get("status", "PENDING_HUMAN_APPROVAL")
        if status == "PENDING_HUMAN_APPROVAL" and draft["action"] in {"MONITOR", "DATA_REVIEW"}:
            status = draft["action"]
        slot = draft.get("plan", {}).get("slot") or {}
        previous = conn.execute(
            "SELECT status FROM scania_proposals WHERE draft_id = %s", (key,)
        ).fetchone()
        with conn.transaction():
            conn.execute(
                "INSERT INTO scania_proposals (draft_id, vehicle_id, time_step, action, priority, "
                "risk_score, slot_start, slot_end, plan_status, status, diagnosis, trace, "
                "order_id, approver, approved_at) VALUES "
                "(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
                "ON CONFLICT (draft_id) DO UPDATE SET status=EXCLUDED.status, "
                "order_id=EXCLUDED.order_id, approver=EXCLUDED.approver, "
                "approved_at=EXCLUDED.approved_at",
                (
                    key,
                    draft["vehicle_id"],
                    draft["observation_step"],
                    draft["action"],
                    draft["priority"]["level"],
                    draft["risk_score"],
                    slot.get("start"),
                    slot.get("end"),
                    draft["plan"]["status"],
                    status,
                    Jsonb(draft.get("diagnosis", {})),
                    Jsonb([]),
                    order["id"] if order else None,
                    order["approver"] if order else None,
                    order["approved_at"] if order else None,
                ),
            )
            if previous is None or previous[0] != status:
                notify(
                    conn,
                    f"Décision {status} (véhicule {draft['vehicle_id']})",
                    f"Proposition {key} ; statut {status}.",
                    key,
                )
                updated += 1
    return updated


def run_once(conn: psycopg.Connection, gmao: Gmao, w: Workshop) -> tuple[int, int]:
    return propose(conn, gmao, w, datetime.now(UTC)), sync(conn, gmao)


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="un seul passage puis arrêt")
    args = parser.parse_args(argv)
    token = os.environ.get("SCANIA_WRITE_TOKEN", "")
    if not token:
        raise SystemExit("SCANIA_WRITE_TOKEN absent : l'agent ne peut pas proposer d'OT")
    gmao = Gmao(os.environ.get("SCANIA_API_URL", "http://localhost:8002"), token)
    interval = float(os.environ.get("SCANIA_AGENT_INTERVAL_S", "10"))
    workshop = Workshop.load()
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    with psycopg.connect(get_settings().postgres_dsn, autocommit=True) as conn:
        while True:
            try:
                made, updated = run_once(conn, gmao, workshop)
                if made or updated:
                    log.info("%d proposition(s), %d validation(s) reportée(s)", made, updated)
            except urllib.error.URLError as e:
                log.warning("API indisponible (%s) ; nouvel essai au prochain tour", e)
            HEARTBEAT_FILE.touch()
            if args.once or stop.wait(interval):
                break


if __name__ == "__main__":
    main()
