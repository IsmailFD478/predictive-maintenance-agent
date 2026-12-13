"""Acceptance check: Docker API vs local API on official *validation* histories.

Reads only the first rows of validation_operational_readouts.csv (never labels, test
or holdout), takes the first N complete vehicles in file order, posts the same history
to both APIs and compares the returned probabilities within an announced tolerance.
This checks deployment equivalence only; it does not measure model performance.
"""

from __future__ import annotations

import argparse
import json
import math
import urllib.request
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

TOLERANCE = 1e-9  # absolute, on risk_within_48_steps


def post(url: str, body: dict) -> dict:
    req = urllib.request.Request(
        url, json.dumps(body).encode(), {"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.loads(r.read())


def histories(csv: Path, n: int, max_rows: int = 500) -> list[dict]:
    chunk = next(pd.read_csv(csv, chunksize=25000))
    order = list(dict.fromkeys(chunk.vehicle_id))[:-1]  # last one may be truncated
    out = []
    for vid in order:
        h = chunk[chunk.vehicle_id == vid].sort_values("time_step")
        if len(h) > max_rows:
            continue
        sensors = [c for c in h.columns if c not in ("vehicle_id", "time_step")]
        obs = [
            {
                "time_step": float(r.time_step),
                "values": {
                    c: (None if pd.isna(r[c]) else float(r[c])) for c in sensors
                },
            }
            for _, r in h.iterrows()
        ]
        out.append({"vehicle_id": int(vid), "observations": obs})
        if len(out) == n:
            break
    return out


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument(
        "--csv",
        type=Path,
        default=Path("data/raw/scania/validation_operational_readouts.csv"),
    )
    p.add_argument("--docker", default="http://localhost:8002")
    p.add_argument("--local", default="http://127.0.0.1:8012")
    p.add_argument("--n", type=int, default=5)
    p.add_argument(
        "--out", type=Path, default=Path("reports/scania-docker/08-predict-compare.json")
    )
    a = p.parse_args()
    rows, ok = [], True
    for body in histories(a.csv, a.n):
        d = post(a.docker + "/predict", body)
        loc = post(a.local + "/predict", body)
        diff = abs(d["risk_within_48_steps"] - loc["risk_within_48_steps"])
        same = diff <= TOLERANCE and all(
            d[k] == loc[k]
            for k in ("time_step", "threshold", "data_incomplete", "status", "time_unit")
        )
        ok &= same and math.isfinite(diff)
        rows.append(
            {
                "vehicle_id": body["vehicle_id"],
                "n_observations": len(body["observations"]),
                "docker": d,
                "local": loc,
                "abs_diff": diff,
                "equivalent": same,
            }
        )
    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "source": "validation_operational_readouts.csv, first complete vehicles in file order",
        "labels_read": False,
        "test_or_holdout_read": False,
        "tolerance_abs": TOLERANCE,
        "docker_health": json.loads(urllib.request.urlopen(a.docker + "/health").read()),
        "local_health": json.loads(urllib.request.urlopen(a.local + "/health").read()),
        "vehicles": rows,
        "all_equivalent": bool(ok and rows),
        "note": "Deployment equivalence only; the model remains RESEARCH_ONLY.",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps(report, indent=2), newline="\n")
    for r in rows:
        print(
            r["vehicle_id"],
            r["n_observations"],
            f"{r['docker']['risk_within_48_steps']:.17g}",
            f"{r['local']['risk_within_48_steps']:.17g}",
            f"diff={r['abs_diff']:.3g}",
            "OK" if r["equivalent"] else "ECART",
        )
    print("all_equivalent:", report["all_equivalent"])
    raise SystemExit(0 if report["all_equivalent"] else 1)


if __name__ == "__main__":
    main()
