"""Score de risque C1 en continu sur les relevés ingérés, avec son explication SHAP.

À chaque tour (``SCANIA_SCORE_INTERVAL_S`` secondes) :

1. cherche les relevés de ``scania_readouts`` pas encore notés par le modèle chargé ;
2. pour chacun, reconstruit l'historique du véhicule **jusqu'à ce relevé inclus** (calcul
   causal, au plus les 500 derniers relevés comme l'API) et appelle ``scania.api.predict``,
   la même fonction que l'API : le tableau de bord et ``/ui`` affichent le même score ;
3. écrit score, seuil, alerte, qualité des données et facteurs SHAP dans ``scania_risk``.

Le modèle est celui de la sélection ``SCANIA_SELECTION``, chargé depuis le registre MLflow
avec toutes les vérifications de ``scania.api.load_selected`` (SHA-256, seuil, colonnes) :
une sélection invalide arrête le service, sans repli sur un autre modèle.

Usage : ``uv run python -m scania.scorer [--once]`` (ou le service ``scania-scorer``).
"""

from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import threading
from pathlib import Path
from typing import Any

import psycopg
from psycopg.types.json import Jsonb

from common.settings import get_settings
from scania.api import Observation, PredictRequest, load_selected, predict

log = logging.getLogger("scania.scorer")

HEARTBEAT_FILE = Path("/tmp/scania-scorer.alive")
MAX_HISTORY = 500
DEFAULT_SELECTION = "artifacts/scania-team/mlflow/c1/selection.json"

PENDING = """
SELECT r.vehicle_id, r.time_step
FROM scania_readouts r
LEFT JOIN scania_risk s
  ON s.vehicle_id = r.vehicle_id AND s.time_step = r.time_step
 AND s.model_name = %(name)s AND s.model_version = %(version)s
WHERE s.vehicle_id IS NULL
ORDER BY r.vehicle_id, r.time_step
"""
HISTORY = """
SELECT time_step, sensor_values FROM scania_readouts
WHERE vehicle_id = %s AND time_step <= %s
ORDER BY time_step DESC LIMIT %s
"""
INSERT = """
INSERT INTO scania_risk (vehicle_id, time_step, risk_score, threshold, alert, data_incomplete,
  readouts_used, model_name, model_version, model_sha256, factors, families)
VALUES (%(vehicle_id)s, %(time_step)s, %(risk_score)s, %(threshold)s, %(alert)s,
  %(data_incomplete)s, %(readouts_used)s, %(model_name)s, %(model_version)s, %(model_sha256)s,
  %(factors)s, %(families)s)
ON CONFLICT DO NOTHING
"""


def load_model(selection: Path, tracking_uri: str | None) -> tuple[dict, dict]:
    """Charge le modèle sélectionné depuis le registre (vérifications de l'API)."""
    s = json.loads(selection.read_text())
    if tracking_uri:
        s["tracking_uri"] = tracking_uri
    return load_selected(s)


def score_step(
    conn: psycopg.Connection, bundle: dict, info: dict, vehicle_id: int, time_step: float
) -> dict[str, Any]:
    """Score causal d'un relevé : historique du véhicule jusqu'à ce pas de temps inclus."""
    rows = conn.execute(HISTORY, (vehicle_id, time_step, MAX_HISTORY)).fetchall()
    observations = [Observation(time_step=t, values=v) for t, v in reversed(rows)]
    result = predict(
        PredictRequest(vehicle_id=vehicle_id, observations=observations),
        bundle,
        info["model_version"],
        info["model_name"],
    )
    explanation = result["explanation"] or {"factors": [], "families": []}
    return {
        "vehicle_id": vehicle_id,
        "time_step": time_step,
        "risk_score": result["risk_score"],
        "threshold": result["threshold"],
        "alert": result["alert"],
        "data_incomplete": result["data_incomplete"],
        "readouts_used": len(observations),
        "model_name": info["model_name"],
        "model_version": info["model_version"],
        "model_sha256": info["model_sha256"],
        "factors": Jsonb(explanation["factors"]),
        "families": Jsonb(explanation["families"]),
    }


def score_pending(conn: psycopg.Connection, bundle: dict, info: dict) -> int:
    """Note tous les relevés en attente ; retourne le nombre de scores écrits."""
    pending = conn.execute(
        PENDING, {"name": info["model_name"], "version": info["model_version"]}
    ).fetchall()
    written = 0
    for vehicle_id, time_step in pending:
        row = score_step(conn, bundle, info, int(vehicle_id), float(time_step))
        with conn.transaction():
            conn.execute(INSERT, row)
        written += 1
    return written


def main(argv: list[str] | None = None) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--once", action="store_true", help="un seul passage puis arrêt")
    args = parser.parse_args(argv)
    settings = get_settings()
    selection = Path(os.environ.get("SCANIA_SELECTION", DEFAULT_SELECTION))
    interval = float(os.environ.get("SCANIA_SCORE_INTERVAL_S", "5"))
    bundle, info = load_model(selection, os.environ.get("MLFLOW_TRACKING_URI"))
    log.info(
        "Modèle %s v%s chargé (SHA-256 vérifié : %s, seuil %.6f)",
        info["model_name"],
        info["model_version"],
        info["sha256_verified"],
        float(bundle["threshold"]),
    )
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    with psycopg.connect(settings.postgres_dsn, autocommit=True) as conn:
        while True:
            written = score_pending(conn, bundle, info)
            if written:
                log.info("%d relevé(s) notés", written)
            HEARTBEAT_FILE.touch()
            if args.once or stop.wait(interval):
                break


if __name__ == "__main__":
    main()
