"""Audit agrégé sur liste positive figée, sans accès aux cibles réservées."""

import hashlib
import json
from itertools import groupby
from pathlib import Path

import numpy as np
import psutil

RAW = Path("data/raw/scania")
DEV = Path("data/processed/scania-dev-consolidated")
COUNTERS = ["171_0", "666_0", "427_0", "837_0", "309_0", "835_0", "370_0", "100_0"]


def allowed_lines(path: Path, ids: set[bytes]):
    """Seul le premier champ est interprété avant le contrôle d'appartenance."""
    with path.open("rb") as stream:
        next(stream)
        for line in stream:
            key, _, rest = line.partition(b",")
            if key in ids:
                yield key, rest


def distribution(values: list) -> dict:
    return dict(
        zip(
            ("min", "q25", "median", "q75", "p95", "max"),
            np.percentile(values, [0, 25, 50, 75, 95, 100]).tolist(),
            strict=True,
        )
    )


def audit() -> dict:
    folds = (DEV / "folds.csv").read_bytes()
    digest = hashlib.sha256(folds).hexdigest()
    if digest != "3f4f37beef6a8342ca8c27c7c4b885167abf3ca6d20f24ba3e5f1ce00a24f9d4":
        raise ValueError("Liste de développement différente")
    ids = {row.split(b",")[0] for row in folds.splitlines()[1:]}
    labels = {k: v.split(b",") for k, v in allowed_lines(RAW / "train_tte.csv", ids)}
    if len(ids) != 19840 or ids != labels.keys():
        raise ValueError("Population inattendue")
    path = RAW / "train_operational_readouts.csv"
    with path.open() as f:
        sensors = f.readline().strip().split(",")[2:]
    if len(sensors) != 105:
        raise ValueError("Schéma inattendu")
    idx = [sensors.index(c) for c in COUNTERS]
    counts = np.zeros(105, dtype=int)
    drops = np.zeros((3, len(idx)), dtype=int)
    seen = set()
    rates, intervals, rows = [], [], []
    for key, group in groupby(allowed_lines(path, ids), lambda x: x[0]):
        if key in seen or psutil.virtual_memory().available < 1.5 * 2**30:
            raise RuntimeError("Ordre des véhicules ou réserve mémoire")
        seen.add(key)
        # Parsing des seules lignes autorisées, champs absents conservés en NaN.
        raw = [r.strip() for _, r in group]
        a = np.array(
            [[float(x) if x and x != b"NA" else np.nan for x in r.split(b",")] for r in raw]
        )
        t = a[:, 0]
        end, event = map(float, labels[key])
        if not (np.isfinite(t).all() and t.min() >= 0 and t.max() <= end and event in (0, 1)):
            raise ValueError("Temps ou suivi invalide")
        delta = np.diff(t).round(9)
        if (delta < 0).any():
            raise ValueError("Retour en arrière")
        intervals.extend(delta.tolist())
        x = a[:, 1:]
        miss = np.isnan(x)
        counts += miss.sum(axis=0)
        rates.append(float(miss.mean()))
        diff = np.diff(x[:, idx], axis=0)
        diff[delta <= 0] = np.nan
        drops[0] += np.isfinite(diff).sum(axis=0)
        drops[1] += (diff < 0).sum(axis=0)
        drops[2] += (diff < 0).any(axis=0)
        cens = (event == 0) & ((end - t) < 48)
        rows.append(
            [
                len(t),
                miss.any(axis=1).sum(),
                miss.any(),
                len(raw) - len(set(raw)),
                (delta == 0).sum(),
                len(delta) >= 2,
                len(set(delta)) > 1,
                cens.sum(),
                cens.any(),
                cens.all(),
                (diff < 0).any(),
                len(delta) == 0,
                miss.all(axis=0).any(),
            ]
        )
    if seen != ids or sum(r[0] for r in rows) != 945957:
        raise ValueError("Couverture incomplète")
    fields = [
        "readouts",
        "rows_missing",
        "vehicles_missing",
        "identical_extra",
        "duplicate_keys",
        "eligible_intervals",
        "irregular",
        "censored",
        "vehicles_censored",
        "no_target",
        "vehicles_drop",
        "single",
        "vehicles_empty_sensor",
    ]
    result = dict(zip(fields, np.sum(rows, axis=0).astype(int).tolist(), strict=True))
    return {
        **result,
        "folds_sha256": digest,
        "vehicles": len(ids),
        "missing": int(counts.sum()),
        "cells": 105 * result["readouts"],
        "missing_by_column": dict(zip(sensors, counts.tolist(), strict=True)),
        "vehicle_missing_fraction": distribution(rates),
        "intervals": len(intervals),
        "delta": distribution(intervals),
        "counter_pairs_drops_vehicles": dict(zip(COUNTERS, drops.T.tolist(), strict=True)),
    }


if __name__ == "__main__":
    output = Path("reports/scania-windows-quality.json")
    data = audit()
    output.write_text(json.dumps(data, indent=2) + "\n", encoding="utf8")
    print({k: v for k, v in data.items() if k != "missing_by_column"})
