"""Entraînement des modèles d'anomalie sur la télémétrie en base, puis versionnage MLflow.

Pour chaque machine : 14 premiers jours = profil sain, 7 suivants = calibration des seuils
(même découpage que l'évaluation). Le détecteur et la logique d'alerte retenus par
l'évaluation multi-graines sont lus dans ``data/processed/anomaly_eval/best.json``
(à défaut : score z + EWMA). Chaque entraînement crée une nouvelle version du modèle
``anomaly-<machine>`` et la passe en production (alias ``production``).

Usage : ``uv run python -m ml.anomaly.train`` (toutes les machines) ou ``--machines PUMP-01``
"""

from __future__ import annotations

import argparse
import json
import logging
from pathlib import Path

import pandas as pd
import psycopg

from common.config import load_fleet_config
from common.settings import get_settings
from ml.anomaly import registry
from ml.anomaly.alarm import AlarmPolicy
from ml.anomaly.dataset import CALIBRATION_DAYS, TRAIN_DAYS, split_labels
from ml.anomaly.model import AnomalyModel
from ml.anomaly.pipeline import features_from_telemetry, load_telemetry, machine_nominal

log = logging.getLogger(__name__)
BEST_CONFIG = Path("data/processed/anomaly_eval/best.json")


def selected_config(path: Path = BEST_CONFIG) -> tuple[str, AlarmPolicy]:
    """Détecteur et politique d'alerte retenus par l'évaluation."""
    if path.exists():
        best = json.loads(path.read_text(encoding="utf-8"))
        return best["detector"], AlarmPolicy(**best["policy"])
    return "zscore", AlarmPolicy(smoothing="ewma")


def train_machine(
    conn: psycopg.Connection,
    machine_id: str,
    detector: str,
    policy: AlarmPolicy,
    seed: int = 0,
) -> AnomalyModel:
    """Entraîne le modèle d'une machine sur ses 21 premiers jours d'historique."""
    fleet = load_fleet_config(get_settings().fleet_config)
    telemetry = load_telemetry(conn, machine_id)
    if telemetry.empty:
        raise ValueError(f"{machine_id} : aucune télémétrie en base")
    start = telemetry["time"].min()
    ref_end = start + pd.Timedelta(days=TRAIN_DAYS + CALIBRATION_DAYS)
    reference = telemetry[telemetry["time"] < ref_end]
    feats, cleaned = features_from_telemetry(reference, machine_nominal(fleet, machine_id))
    split = split_labels(pd.DatetimeIndex(feats.index), start)
    train, calib = feats[split == "train"], feats[split == "calibration"]
    if len(train) < 100 or len(calib) < 30:
        raise ValueError(f"{machine_id} : historique sain insuffisant ({len(train)}/{len(calib)})")
    model = AnomalyModel(machine_id, detector, policy, seed=seed).fit(train, calib)
    model.drift_reference = cleaned.drift_reference
    return model


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    parser = argparse.ArgumentParser(description="Entraîne et versionne les modèles d'anomalie.")
    parser.add_argument("--machines", help="identifiants séparés par des virgules")
    parser.add_argument("--detector", help="force un détecteur (zscore, iforest, autoencoder)")
    parser.add_argument("--no-promote", action="store_true", help="ne pas passer en production")
    args = parser.parse_args(argv)

    settings = get_settings()
    fleet = load_fleet_config(settings.fleet_config)
    registry.configure(settings.mlflow_tracking_uri)
    detector, policy = selected_config()
    detector = args.detector or detector
    machines = args.machines.split(",") if args.machines else [m.id for m in fleet.machines]
    with psycopg.connect(settings.postgres_dsn) as conn:
        for machine_id in machines:
            model = train_machine(conn, machine_id, detector, policy)
            assert model.calibration is not None
            version = registry.log_and_register(
                model,
                metrics={"threshold": model.calibration.threshold},
                set_production=not args.no_promote,
            )
            log.info(
                "%s : %s + %s, seuil %.2f → version %s%s",
                machine_id,
                detector,
                policy.smoothing,
                model.calibration.threshold,
                version,
                "" if args.no_promote else " (production)",
            )


if __name__ == "__main__":
    main()
