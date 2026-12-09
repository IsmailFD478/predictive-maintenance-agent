"""Chaîne commune entraînement / scoring sur les données de la base.

``load_telemetry`` → ``clean_machine`` → ``compute_window_features`` : exactement les
mêmes étapes que dans l'évaluation, appliquées à la télémétrie stockée par l'ingestion.
"""

from __future__ import annotations

from datetime import datetime

import pandas as pd
import psycopg

from common.config import FleetConfig
from ml.features.windows import WindowConfig, compute_window_features
from preprocessing.clean import MEASURES, CleaningResult, clean_machine


def load_telemetry(
    conn: psycopg.Connection,
    machine_id: str,
    start: datetime | None = None,
    end: datetime | None = None,
) -> pd.DataFrame:
    """Télémétrie d'une machine (colonnes ``time`` + mesures), triée par temps."""
    clauses, params = ["machine_id = %s"], [machine_id]
    if start is not None:
        clauses.append("time >= %s")
        params.append(start)  # type: ignore[arg-type]
    if end is not None:
        clauses.append("time <= %s")
        params.append(end)  # type: ignore[arg-type]
    rows = conn.execute(
        f"SELECT time, {', '.join(MEASURES)} FROM telemetry "
        f"WHERE {' AND '.join(clauses)} ORDER BY time",
        params,
    ).fetchall()
    frame = pd.DataFrame(rows, columns=["time", *MEASURES])
    frame["time"] = pd.to_datetime(frame["time"], utc=True)
    return frame.astype({m: float for m in MEASURES})


def machine_nominal(fleet: FleetConfig, machine_id: str) -> dict[str, float]:
    """Valeurs nominales du type de la machine (plancher du nettoyage)."""
    return fleet.machine_types[fleet.machine(machine_id).type].nominal.model_dump()


def features_from_telemetry(
    telemetry: pd.DataFrame,
    nominal: dict[str, float],
    drift_reference: dict[str, float] | None = None,
    window: WindowConfig | None = None,
) -> tuple[pd.DataFrame, CleaningResult]:
    """Nettoyage puis indicateurs par fenêtre."""
    cleaned = clean_machine(telemetry, nominal, drift_reference=drift_reference)
    return compute_window_features(cleaned.data, window), cleaned
