"""Scoring continu des anomalies (service ``anomaly-scorer``).

Toutes les ``interval`` secondes, pour chaque machine ayant un modèle en production :

1. relit la télémétrie récente (``lookback`` jours : assez pour que le lissage EWMA soit
   « chaud » et que le contrôle de dérive voie plusieurs arrêts) ;
2. nettoie (avec la référence de dérive stockée dans le modèle) et calcule les indicateurs ;
3. score les fenêtres avec le modèle chargé **par version** depuis MLflow ;
4. écrit les scores (``anomaly_scores``), les indicateurs (``features``) et les événements
   (``anomalies``) : début d'alerte et aggravation (``kind='machine'``), défaut de capteur
   (``kind='data_quality'``).

``--backfill`` traite tout l'historique en une passe (remplissage initial de Grafana).

Usage : ``uv run python -m ml.anomaly.scorer [--once] [--backfill]``
"""

from __future__ import annotations

import argparse
import logging
import signal
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import psycopg
from psycopg.types.json import Jsonb

from common.config import FleetConfig, load_fleet_config
from common.settings import get_settings
from ml.anomaly import registry
from ml.anomaly.alarm import SEVERITIES
from ml.anomaly.pipeline import features_from_telemetry, load_telemetry, machine_nominal
from ml.features.windows import feature_names

log = logging.getLogger("scorer")
HEARTBEAT_FILE = Path("/tmp/scorer.alive")
WINDOW_LABEL = "1h"


class Scorer:
    """Charge les modèles en production et score les nouvelles fenêtres."""

    def __init__(
        self,
        fleet: FleetConfig,
        lookback_days: float = 7.0,
        write_horizon_hours: float = 24.0,
    ) -> None:
        self.fleet = fleet
        self.lookback = timedelta(days=lookback_days)
        self.write_horizon = timedelta(hours=write_horizon_hours)
        self.models: dict[str, registry.LoadedModel] = {}

    def _model(self, machine_id: str) -> registry.LoadedModel | None:
        """Modèle en production (rechargé si l'alias pointe vers une nouvelle version)."""
        version = registry.production_version(machine_id)
        if version is None:
            return None
        cached = self.models.get(machine_id)
        if cached is None or cached.version != version:
            self.models[machine_id] = registry.load(machine_id, version)
            log.info("%s : modèle version %s chargé", machine_id, version)
        return self.models[machine_id]

    def score_machine(
        self, conn: psycopg.Connection, machine_id: str, backfill: bool = False
    ) -> dict[str, Any] | None:
        """Score une machine ; retourne un résumé (None si rien à faire)."""
        loaded = self._model(machine_id)
        if loaded is None:
            log.warning("%s : aucun modèle en production", machine_id)
            return None
        last = conn.execute(
            "SELECT max(time) FROM telemetry WHERE machine_id = %s", (machine_id,)
        ).fetchone()
        if last is None or last[0] is None:
            return None
        newest = last[0]
        start = None if backfill else newest - self.lookback
        telemetry = load_telemetry(conn, machine_id, start=start, end=newest)
        model = loaded.model
        feats, _ = features_from_telemetry(
            telemetry, machine_nominal(self.fleet, machine_id), model.drift_reference
        )
        if feats.empty:
            return None
        result = model.score(feats)
        horizon = feats.index.min() if backfill else newest - self.write_horizon
        recent = result.index >= horizon
        self._write_scores(conn, machine_id, loaded.version, feats[recent], result[recent])
        self._write_features(conn, machine_id, feats[recent])
        n_events = self._write_events(conn, machine_id, loaded.version, feats, result, horizon)
        conn.commit()
        latest = result.index.max()
        return {
            "machine_id": machine_id,
            "version": loaded.version,
            "windows": int(recent.sum()),
            "alarm": bool(result["alarm"].iloc[-1]),
            "severity": result["severity"].iloc[-1],
            "events": n_events,
            "data_lag_min": (newest - latest).total_seconds() / 60,
        }

    @staticmethod
    def _write_scores(
        conn: psycopg.Connection,
        machine_id: str,
        version: str,
        feats: pd.DataFrame,
        result: pd.DataFrame,
    ) -> None:
        rows = [
            (
                t,
                machine_id,
                version,
                None if np.isnan(r.score) else float(r.score),
                None if np.isnan(r.smoothed) else float(r.smoothed),
                float(r.threshold),
                bool(r.alarm),
                r.severity,
                feats.at[t, "dq_issue"],
            )
            for t, r in result.iterrows()
        ]
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO anomaly_scores (time, machine_id, model_version, score, smoothed,
                    threshold, alarm, severity, dq_issue)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (machine_id, time) DO UPDATE SET
                    model_version = EXCLUDED.model_version, score = EXCLUDED.score,
                    smoothed = EXCLUDED.smoothed, threshold = EXCLUDED.threshold,
                    alarm = EXCLUDED.alarm, severity = EXCLUDED.severity,
                    dq_issue = EXCLUDED.dq_issue, scored_at = now()
                """,
                rows,
            )

    @staticmethod
    def _write_features(conn: psycopg.Connection, machine_id: str, feats: pd.DataFrame) -> None:
        long = feats[feature_names()].stack().reset_index()
        long.columns = ["time", "feature_name", "value"]
        rows = [
            (r.time, machine_id, WINDOW_LABEL, r.feature_name, float(r.value))
            for r in long.itertuples()
        ]
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO features (time, machine_id, window_size, feature_name, value)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (machine_id, window_size, feature_name, time)
                DO UPDATE SET value = EXCLUDED.value
                """,
                rows,
            )

    @staticmethod
    def _write_events(
        conn: psycopg.Connection,
        machine_id: str,
        version: str,
        feats: pd.DataFrame,
        result: pd.DataFrame,
        horizon: pd.Timestamp,
    ) -> int:
        """Événements : début / aggravation d'alerte machine, apparition d'un défaut capteur."""
        events: list[tuple[Any, ...]] = []
        rank = {s: i for i, s in enumerate(SEVERITIES)}
        prev_level, prev_dq = -1, ""
        for t, r in result.iterrows():
            # un événement par nouveau palier atteint dans l'épisode d'alerte (pas de doublon
            # si la sévérité oscille entre deux paliers)
            level = rank[r.severity] if r.alarm and r.severity else -1
            if level > prev_level and level >= 0 and t >= horizon:
                events.append(
                    (t, machine_id, float(r.smoothed), r.severity,
                     Jsonb(r.top_contributors), version, "machine")
                )  # fmt: skip
            prev_level = max(prev_level, level) if r.alarm else -1
            dq = feats.at[t, "dq_issue"]
            if dq and dq != prev_dq and t >= horizon:
                issues = [
                    {"sensor": item.split(":")[0], "issue": item.split(":")[1]}
                    for item in dq.split(";")
                ]
                events.append(
                    (t, machine_id, 0.0, "medium", Jsonb(issues), version, "data_quality")
                )
            prev_dq = dq
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO anomalies (time, machine_id, score, severity, top_contributors,
                    model_version, kind)
                VALUES (%s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (machine_id, time, kind, severity) DO NOTHING
                """,
                events,
            )
        return len(events)

    def run_once(self, conn: psycopg.Connection, backfill: bool = False) -> list[dict[str, Any]]:
        """Un passage sur toutes les machines."""
        summaries = []
        for machine in self.fleet.machines:
            try:
                summary = self.score_machine(conn, machine.id, backfill=backfill)
            except Exception:  # une machine en erreur ne bloque pas les autres
                conn.rollback()
                log.exception("%s : échec du scoring", machine.id)
                continue
            if summary:
                summaries.append(summary)
                log.info(
                    "%s v%s : %d fenêtres, alerte=%s %s, %d événement(s), retard données %.0f min",
                    summary["machine_id"], summary["version"], summary["windows"],
                    summary["alarm"], summary["severity"] or "", summary["events"],
                    summary["data_lag_min"],
                )  # fmt: skip
        HEARTBEAT_FILE.touch()
        return summaries


def main(argv: list[str] | None = None) -> None:
    """Point d'entrée CLI."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    for noisy in ("mlflow", "urllib3", "alembic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    parser = argparse.ArgumentParser(description="Scoring continu des anomalies.")
    parser.add_argument("--interval", type=float, default=300.0, help="secondes entre passages")
    parser.add_argument("--once", action="store_true", help="un seul passage")
    parser.add_argument("--backfill", action="store_true", help="tout l'historique, une fois")
    args = parser.parse_args(argv)

    settings = get_settings()
    registry.configure(settings.mlflow_tracking_uri)
    scorer = Scorer(load_fleet_config(settings.fleet_config))
    stop = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    with psycopg.connect(settings.postgres_dsn) as conn:
        if args.once or args.backfill:
            t0 = time.perf_counter()
            scorer.run_once(conn, backfill=args.backfill)
            log.info("Passage terminé en %.1f s", time.perf_counter() - t0)
            return
        while not stop.is_set():
            t0 = time.perf_counter()
            scorer.run_once(conn)
            log.info("Passage terminé en %.1f s (%s)", time.perf_counter() - t0,
                     datetime.now(UTC).isoformat(timespec="seconds"))  # fmt: skip
            stop.wait(args.interval)


if __name__ == "__main__":
    main()
