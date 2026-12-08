"""Service d'ingestion : MQTT → validation → TimescaleDB.

- s'abonne à ``factory/+/+/+/telemetry`` (QoS 1, session persistante : les messages
  reçus par le broker pendant un redémarrage du service ne sont pas perdus) ;
- valide chaque message (``ingestion.validate``) ;
- écrit par lots (``BATCH_SIZE`` messages ou ``FLUSH_INTERVAL_S`` secondes) ;
- ignore les doublons (contrainte unique ``(machine_id, time)``) ;
- trace chaque rejet dans ``ingestion_rejects``.

Usage : ``uv run python -m ingestion.service`` (ou le service ``ingestion`` du docker-compose).
"""

from __future__ import annotations

import json
import logging
import queue
import signal
import threading
import time
from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import paho.mqtt.client as mqtt
import psycopg
from psycopg.types.json import Jsonb

from common.config import FleetConfig, load_fleet_config
from common.settings import Settings, get_settings
from db.migrate import migrate
from ingestion.validate import MEASURES, ClockGuard, Rejection, process

log = logging.getLogger("ingestion")

SUBSCRIPTION = "factory/+/+/+/telemetry"
CLIENT_ID = "ingestion-service"
BATCH_SIZE = 500
FLUSH_INTERVAL_S = 1.0
STATS_INTERVAL_S = 30.0
HEARTBEAT_FILE = Path("/tmp/ingestion.alive")

INSERT_TELEMETRY = (
    f"INSERT INTO telemetry (time, machine_id, {', '.join(MEASURES)}) "
    f"VALUES (%(time)s, %(machine_id)s, {', '.join(f'%({m})s' for m in MEASURES)}) "
    "ON CONFLICT (machine_id, time) DO NOTHING"
)
INSERT_REJECT = (
    "INSERT INTO ingestion_rejects (received_at, machine_id, msg_time, topic, reason, detail, "
    "payload) VALUES (%s, %s, %s, %s, %s, %s, %s)"
)


@dataclass
class Stats:
    """Compteurs cumulés."""

    received: int = 0
    inserted: int = 0
    duplicates: int = 0
    rejected: Counter[str] = field(default_factory=Counter)

    def summary(self) -> str:
        reasons = ", ".join(f"{k}={v}" for k, v in sorted(self.rejected.items())) or "aucun"
        return (
            f"reçus={self.received} insérés={self.inserted} doublons={self.duplicates} "
            f"rejets: {reasons}"
        )


@dataclass(frozen=True)
class Incoming:
    """Message brut reçu du broker."""

    topic: str
    payload: bytes
    received_at: datetime


class IngestionService:
    """Consommateur MQTT et écrivain par lots."""

    def __init__(self, settings: Settings, fleet: FleetConfig) -> None:
        self.settings = settings
        self.fleet = fleet
        self.inbox: queue.Queue[Incoming] = queue.Queue(maxsize=200_000)
        self.stop_event = threading.Event()
        self.stats = Stats()
        self.clock = ClockGuard()
        self.client = mqtt.Client(
            mqtt.CallbackAPIVersion.VERSION2, client_id=CLIENT_ID, clean_session=False
        )
        self.client.on_connect = self._on_connect
        self.client.on_message = self._on_message
        self.client.max_inflight_messages_set(1000)

    # -- MQTT -------------------------------------------------------------------------
    def _on_connect(self, client: mqtt.Client, _u: Any, _f: Any, reason: Any, _p: Any) -> None:
        if reason.is_failure:
            log.error("Connexion MQTT refusée : %s", reason)
            return
        client.subscribe(SUBSCRIPTION, qos=1)
        log.info("Abonné à %s", SUBSCRIPTION)

    def _on_message(self, _c: mqtt.Client, _u: Any, msg: mqtt.MQTTMessage) -> None:
        self.inbox.put(Incoming(msg.topic, msg.payload, datetime.now(UTC)))

    # -- base de données ------------------------------------------------------------------
    def _load_clock_state(self, conn: psycopg.Connection) -> None:
        rows = conn.execute("SELECT machine_id, max(time) FROM telemetry GROUP BY 1").fetchall()
        self.clock.last.update({machine: ts for machine, ts in rows})
        log.info("Dernier horodatage connu pour %d machine(s)", len(rows))

    def _flush(self, conn: psycopg.Connection, batch: list[Incoming]) -> None:
        rows: list[dict[str, Any]] = []
        rejects: list[tuple[Any, ...]] = []
        now = datetime.now(UTC)
        for item in batch:
            accepted, rejections = process(item.topic, item.payload, self.fleet, self.clock, now)
            if accepted is not None:
                rows.append(accepted.row)
            for r in rejections:
                rejects.append(self._reject_row(item, r))
                self.stats.rejected[r.reason] += 1
        with conn.transaction(), conn.cursor() as cur:
            if rows:
                cur.executemany(INSERT_TELEMETRY, rows)
                inserted = max(cur.rowcount, 0)
                self.stats.inserted += inserted
                self.stats.duplicates += len(rows) - inserted
            if rejects:
                cur.executemany(INSERT_REJECT, rejects)
        self.stats.received += len(batch)

    @staticmethod
    def _reject_row(item: Incoming, r: Rejection) -> tuple[Any, ...]:
        payload = item.payload.decode("utf-8", errors="replace")
        return (
            item.received_at,
            r.machine_id,
            r.msg_time,
            item.topic,
            r.reason,
            Jsonb(json.loads(json.dumps(r.detail, default=str))),
            payload,
        )

    # -- boucle principale ----------------------------------------------------------------
    def run(self) -> None:
        """Démarre le service jusqu'à SIGINT / SIGTERM."""
        with psycopg.connect(self.settings.postgres_dsn, autocommit=True) as conn:
            migrate(conn)
            self._load_clock_state(conn)
            conn.autocommit = False
            self.client.connect(self.settings.mqtt_host, self.settings.mqtt_port, keepalive=30)
            self.client.loop_start()
            try:
                self._writer_loop(conn)
            finally:
                self.client.loop_stop()
                self.client.disconnect()
                log.info("Arrêt. %s", self.stats.summary())

    def _writer_loop(self, conn: psycopg.Connection) -> None:
        last_stats = time.monotonic()
        while not self.stop_event.is_set() or not self.inbox.empty():
            batch = self._next_batch()
            if batch:
                self._flush(conn, batch)
            HEARTBEAT_FILE.touch()
            if time.monotonic() - last_stats >= STATS_INTERVAL_S:
                log.info(self.stats.summary())
                last_stats = time.monotonic()

    def _next_batch(self) -> list[Incoming]:
        batch: list[Incoming] = []
        deadline = time.monotonic() + FLUSH_INTERVAL_S
        while len(batch) < BATCH_SIZE:
            timeout = deadline - time.monotonic()
            if timeout <= 0:
                break
            try:
                batch.append(self.inbox.get(timeout=timeout))
            except queue.Empty:
                break
        return batch

    def stop(self, *_args: Any) -> None:
        """Demande l'arrêt propre (vide la file avant de quitter)."""
        log.info("Arrêt demandé")
        self.stop_event.set()


def main() -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    settings = get_settings()
    service = IngestionService(settings, load_fleet_config(settings.fleet_config))
    signal.signal(signal.SIGTERM, service.stop)
    signal.signal(signal.SIGINT, service.stop)
    service.run()


if __name__ == "__main__":
    main()
