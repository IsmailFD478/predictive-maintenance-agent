"""Diffusion MQTT d'un run généré (``corrupted.parquet``).

Rejoue le journal des messages dans l'ordre d'émission, défauts compris (doublons,
horodatages aberrants, valeurs nulles…), sur ``factory/{site}/{line}/{machine_id}/telemetry``.

- ``--speed 0`` (défaut) : historique, aussi vite que ``--rate`` le permet ;
- ``--speed N`` : temps réel accéléré N fois (60 = une minute simulée par seconde).

Exemples ::

    uv run python -m simulator.stream --latest
    uv run python -m simulator.stream --run data/raw/<run_id> --speed 60 --machines PUMP-01
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import time
from collections import deque
from pathlib import Path

import paho.mqtt.client as mqtt
import pandas as pd

from common.config import load_fleet_config
from common.settings import get_settings
from ingestion.validate import MEASURES, topic_for

log = logging.getLogger("stream")


def latest_run(root: Path) -> Path:
    """Run ``fleet`` le plus récent contenant un journal de messages."""
    runs = sorted(
        (p.parent for p in root.glob("fleet-*/corrupted.parquet")),
        key=lambda p: p.stat().st_mtime,
    )
    if not runs:
        raise FileNotFoundError(f"aucun run fleet avec corrupted.parquet dans {root}")
    return runs[-1]


def to_payload(row: dict[str, object]) -> str:
    """Message JSON (NaN → null, horodatage ISO 8601 UTC)."""
    ts = pd.Timestamp(row["time"]).tz_convert("UTC")
    body: dict[str, object] = {
        "machine_id": row["machine_id"],
        "timestamp": ts.strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    for name in MEASURES:
        value = float(row[name])  # type: ignore[arg-type]
        body[name] = None if math.isnan(value) else round(value, 4)
    return json.dumps(body)


def stream(
    run_dir: Path,
    *,
    speed: float = 0.0,
    rate: float = 3000.0,
    machines: list[str] | None = None,
    limit: int | None = None,
) -> int:
    """Publie les messages du run ; retourne le nombre de messages envoyés."""
    settings = get_settings()
    fleet = load_fleet_config(settings.fleet_config)
    lines = {m.id: m.line for m in fleet.machines}
    messages = pd.read_parquet(run_dir / "corrupted.parquet")
    if machines:
        messages = messages[messages["machine_id"].isin(machines)]
    if limit:
        messages = messages.head(limit)
    if messages.empty:
        log.warning("aucun message à diffuser")
        return 0

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.max_inflight_messages_set(1000)
    client.connect(settings.mqtt_host, settings.mqtt_port, keepalive=30)
    client.loop_start()

    pending: deque[mqtt.MQTTMessageInfo] = deque()
    t0 = time.monotonic()
    e0 = messages["emitted_at"].iloc[0]
    sent = 0
    try:
        for row in messages.to_dict("records"):
            if speed > 0:
                target = t0 + (row["emitted_at"] - e0).total_seconds() / speed
            else:
                target = t0 + sent / rate
            delay = target - time.monotonic()
            if delay > 0:
                time.sleep(delay)
            topic = topic_for(fleet.site, lines[str(row["machine_id"])], str(row["machine_id"]))
            pending.append(client.publish(topic, to_payload(row), qos=1))
            sent += 1
            while len(pending) > 2000:
                pending.popleft().wait_for_publish(timeout=30)
            if sent % 50_000 == 0:
                log.info("%d / %d messages envoyés", sent, len(messages))
        for info in pending:
            info.wait_for_publish(timeout=30)
    finally:
        client.loop_stop()
        client.disconnect()
    elapsed = time.monotonic() - t0
    log.info("%d messages envoyés en %.1f s (%.0f msg/s)", sent, elapsed, sent / max(elapsed, 1e-9))
    return sent


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Diffuse un run généré sur MQTT.")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--run", type=Path, help="répertoire du run")
    source.add_argument("--latest", action="store_true", help="run le plus récent de data/raw")
    parser.add_argument("--speed", type=float, default=0.0, help="accélération (0 = historique)")
    parser.add_argument("--rate", type=float, default=3000.0, help="msg/s max en mode historique")
    parser.add_argument("--machines", help="identifiants séparés par des virgules")
    parser.add_argument("--limit", type=int, help="nombre maximal de messages")
    args = parser.parse_args(argv)
    run_dir = latest_run(Path("data/raw")) if args.latest else args.run
    log.info("Diffusion de %s", run_dir)
    stream(
        run_dir,
        speed=args.speed,
        rate=args.rate,
        machines=args.machines.split(",") if args.machines else None,
        limit=args.limit,
    )


if __name__ == "__main__":
    main()
