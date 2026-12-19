"""Diffusion MQTT de relevés SCANIA réels : le parc rejoué de la démonstration.

Le parc ne contient **que des véhicules de développement**, jamais les 3 710 véhicules
réservés à l'évaluation finale (``data/processed/scania-v2/protocol.json``) :

- par défaut, les 6 véhicules du jeu de démonstration figé d'Asmaa
  (``data/processed/scania-demo``, chaque fichier contrôlé par son SHA-256) ;
- ``--development N`` ajoute N autres véhicules de développement tirés au hasard
  (graine enregistrée), avec tout leur historique de relevés.

Ces véhicules ont servi à l'entraînement de C1 : la démonstration montre le
fonctionnement de la chaîne, pas la performance du modèle.

Les relevés sont publiés dans l'ordre des pas de temps sur ``scania/{vehicle_id}/readout``.
Les pas de temps sont anonymisés : ``--speed`` règle seulement le rythme de la
diffusion (pas de temps par seconde réelle), sans les convertir en heures.

Exemples ::

    uv run python -m scania.replay --reset
    uv run python -m scania.replay --development 20 --seed 7 --speed 20
"""

from __future__ import annotations

import argparse
import json
import logging
import math
import secrets
import time
from pathlib import Path

import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from common.settings import get_settings
from ingestion.scania_validate import readout_payload, sensor_names, topic_for

log = logging.getLogger("scania.replay")

RAW = Path("data/raw/scania")
DEMO = Path("data/processed/scania-demo")
PROTOCOL = Path("data/processed/scania-v2/protocol.json")


def reserved_ids(path: Path = PROTOCOL) -> set[int]:
    """Véhicules réservés à l'évaluation finale (jamais rejoués)."""
    if not path.exists():
        raise FileNotFoundError(
            f"{path} absent : lancer `make scania-protocol` (préparation, sans entraînement)"
        )
    return {int(v) for v in json.loads(path.read_text())["reserved_ids"]}


def demo_fleet(folder: Path = DEMO) -> tuple[pd.DataFrame, list[dict]]:
    """Relevés et description des véhicules du jeu de démonstration (empreintes vérifiées)."""
    from scania.api import file_sha256

    manifest = json.loads((folder / "manifest.json").read_text())
    rows, vehicles = [], []
    for v in manifest["vehicles"]:
        path = folder / "vehicles" / f"{v['vehicle_id']}.json"
        if file_sha256(path) != v["payload_sha256"]:
            raise ValueError(f"{path} : empreinte différente du manifeste")
        payload = json.loads(path.read_text())
        for obs in payload["observations"]:
            rows.append(
                {"vehicle_id": v["vehicle_id"], "time_step": obs["time_step"], **obs["values"]}
            )
        vehicles.append(
            {"vehicle_id": v["vehicle_id"], "source": "demo", "category": v["category"]}
        )
    return pd.DataFrame(rows), vehicles


def development_fleet(
    count: int, seed: int, exclude: set[int], raw: Path = RAW
) -> tuple[pd.DataFrame, list[dict]]:
    """``count`` véhicules de développement (train officiel hors réservés), tout l'historique."""
    import pyarrow as pa
    import pyarrow.compute as pc
    import pyarrow.csv as pcsv

    tte = pd.read_csv(raw / "train_tte.csv")
    pool = sorted(set(tte.vehicle_id) - reserved_ids() - exclude)
    chosen = sorted(pd.Series(pool).sample(n=count, random_state=seed).tolist())
    wanted = pa.array(chosen)
    reader = pcsv.open_csv(raw / "train_operational_readouts.csv")
    batches = []
    for batch in reader:  # lecture en flux : seuls les véhicules choisis restent en mémoire
        mask = pc.is_in(batch.column("vehicle_id"), value_set=wanted)
        if pc.any(mask).as_py():
            batches.append(batch.filter(mask))
    table = pa.Table.from_batches(batches).to_pandas()
    vehicles = [{"vehicle_id": int(v), "source": "development", "category": None} for v in chosen]
    return table, vehicles


def register(conn: psycopg.Connection, vehicles: list[dict], raw: Path = RAW) -> None:
    """Enregistre le parc (spécifications officielles comprises) dans ``scania_vehicles``."""
    specs = pd.read_csv(raw / "train_specifications.csv").set_index("vehicle_id")
    with conn.transaction():
        for v in vehicles:
            spec = specs.loc[v["vehicle_id"]].to_dict() if v["vehicle_id"] in specs.index else {}
            conn.execute(
                "INSERT INTO scania_vehicles (vehicle_id, source, category, specifications) "
                "VALUES (%s, %s, %s, %s) ON CONFLICT (vehicle_id) DO UPDATE SET "
                "source = EXCLUDED.source, category = EXCLUDED.category, "
                "specifications = EXCLUDED.specifications",
                (v["vehicle_id"], v["source"], v["category"], Jsonb(spec)),
            )


def reset(conn: psycopg.Connection) -> None:
    """Vide le parc rejoué : véhicules, relevés, scores et propositions suivies.

    La GMAO simulée (SQLite de l'API) n'est pas touchée : ses ordres restent tracés.
    """
    with conn.transaction():
        conn.execute("TRUNCATE scania_readouts, scania_risk, scania_proposals, scania_vehicles")


def missing_readouts(conn: psycopg.Connection, readouts: pd.DataFrame) -> pd.DataFrame:
    """Select only readouts absent from the database, while rejecting unexpected history."""
    expected = readouts[["vehicle_id", "time_step"]]
    if expected.duplicated().any():
        raise ValueError("Duplicate readouts in the replay source")
    existing = pd.DataFrame(
        conn.execute("SELECT vehicle_id, time_step FROM scania_readouts").fetchall(),
        columns=["vehicle_id", "time_step"],
    )
    if existing.empty:
        return readouts
    if existing.duplicated().any():
        raise RuntimeError("Database contains duplicate readouts")
    comparison = existing.merge(
        expected, on=["vehicle_id", "time_step"], how="left", indicator=True
    )
    if (comparison["_merge"] == "left_only").any():
        raise RuntimeError("Database contains readouts outside the selected replay fleet")
    remaining = readouts.merge(existing, on=["vehicle_id", "time_step"], how="left", indicator=True)
    return remaining.loc[remaining["_merge"] == "left_only", readouts.columns]


def publish(readouts: pd.DataFrame, speed: float, host: str, port: int) -> int:
    """Publie les relevés par pas de temps croissant ; ``speed`` = pas de temps par seconde."""
    import paho.mqtt.client as mqtt

    sensors = list(sensor_names())
    absent = set(sensors) - set(readouts.columns)
    if absent:
        raise ValueError(f"Capteurs absents des relevés à diffuser : {sorted(absent)[:5]}")
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2, client_id=f"scania-replay-{secrets.token_hex(3)}"
    )
    client.connect(host, port, keepalive=30)
    client.loop_start()
    ordered = readouts.sort_values(["time_step", "vehicle_id"], kind="stable")
    start = time.monotonic()
    first = float(ordered.time_step.iloc[0]) if len(ordered) else 0.0
    sent = 0
    try:
        # to_dict garde les noms de capteurs tels quels (itertuples renommerait « 171_0 »).
        for r in ordered.to_dict("records"):
            if speed > 0:
                wait = (float(r["time_step"]) - first) / speed - (time.monotonic() - start)
                if wait > 0:
                    time.sleep(wait)
            values = {s: r.get(s) for s in sensors}
            values = {
                k: (None if v is None or (isinstance(v, float) and math.isnan(v)) else v)
                for k, v in values.items()
            }
            info = client.publish(
                topic_for(int(r["vehicle_id"])),
                readout_payload(int(r["vehicle_id"]), float(r["time_step"]), values),
                qos=1,
            )
            info.wait_for_publish(timeout=10)
            sent += 1
    finally:
        client.loop_stop()
        client.disconnect()
    return sent


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument(
        "--development", type=int, default=0, help="véhicules de développement en plus"
    )
    parser.add_argument("--seed", type=int, default=None, help="graine du tirage (enregistrée)")
    parser.add_argument("--no-demo", action="store_true", help="sans le jeu de démonstration")
    parser.add_argument(
        "--speed", type=float, default=10.0, help="pas de temps par seconde (0 = au plus vite)"
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="vide d'abord tout le parc rejoué (relevés, scores, propositions)",
    )
    args = parser.parse_args(argv)
    frames, vehicles = [], []
    if not args.no_demo:
        demo, demo_vehicles = demo_fleet()
        frames.append(demo)
        vehicles += demo_vehicles
    reserved = reserved_ids()
    if args.development:
        seed = args.seed if args.seed is not None else secrets.randbits(31)
        log.info("Tirage de %d véhicules de développement, graine %d", args.development, seed)
        dev, dev_vehicles = development_fleet(
            args.development, seed, {v["vehicle_id"] for v in vehicles}
        )
        frames.append(dev)
        vehicles += dev_vehicles
    if not frames:
        parser.error("parc vide : retirer --no-demo ou ajouter --development N")
    ids = [v["vehicle_id"] for v in vehicles]
    if set(ids) & reserved:
        raise RuntimeError("Un véhicule réservé à l'évaluation finale a été sélectionné")
    readouts = pd.concat(frames, ignore_index=True)

    settings = get_settings()
    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        if args.reset:
            reset(conn)
        pending = missing_readouts(conn, readouts)
        register(conn, vehicles)
    log.info(
        "Parc : %d véhicules, %d relevés ; diffusion à %s pas/s",
        len(ids),
        len(readouts),
        args.speed,
    )
    sent = publish(pending, args.speed, settings.mqtt_host, settings.mqtt_port)
    log.info("%d relevés publiés", sent)


if __name__ == "__main__":
    main()
