"""Small frozen demonstration set of development vehicles (never reserved vehicles).

Six vehicles of the development evaluation set (data/processed/scania-dev-consolidated),
drawn with a fixed seed, two per category: repaired within 48 steps of the evaluated
instant, repaired later, and not repaired during follow-up. For each, the anonymous readouts
up to the evaluated instant become a /predict payload. These vehicles were used to train the
final model: the demonstration checks that the application works, not how well it performs.

    python -m scania.demo build      # writes data/processed/scania-demo/ (refuses overwrite)
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from scania import final_config as fc
from scania.construction import sha256

SEED = 20261225
PER_CATEGORY = 2
MAX_OBSERVATIONS = 500  # PredictRequest limit; no truncation (it would change the features)
OUT = Path("data/processed/scania-demo")
CATEGORIES = {
    "repaired_within_48": "Réparé dans les 48 pas suivant l'instant présenté",
    "repaired_later": "Réparé plus de 48 pas après l'instant présenté",
    "not_repaired_during_follow_up": "Non réparé pendant le suivi",
}
NOTICE = (
    "Véhicule de développement ayant servi à l'entraînement du modèle final : "
    "la démonstration vérifie le fonctionnement, pas la performance."
)


def category(row) -> str:
    if row.repaired == 1 and row.target == 1:
        return "repaired_within_48"
    if row.repaired == 1:
        return "repaired_later"
    return "not_repaired_during_follow_up"


def choose(ev: pd.DataFrame, reserved: set, seed: int = SEED) -> pd.DataFrame:
    """Fixed draw of PER_CATEGORY vehicles per category (sorted ids, seeded permutation)."""
    if set(ev.vehicle_id) & reserved:
        raise ValueError("Reserved vehicle in the development evaluation set")
    ev = ev[ev.pos + 1 <= MAX_OBSERVATIONS].copy()
    ev["category"] = [category(r) for r in ev.itertuples()]
    rng = np.random.default_rng(seed)
    parts = []
    for name in CATEGORIES:
        pool = ev[ev.category == name].sort_values("vehicle_id")
        parts.append(pool.iloc[np.sort(rng.permutation(len(pool))[:PER_CATEGORY])])
    out = pd.concat(parts, ignore_index=True)
    if set(out.vehicle_id) & reserved:
        raise ValueError("Reserved vehicle selected")
    return out


def payload(vid: int, history: pd.DataFrame, pos: int, sensors: list) -> dict:
    h = history.sort_values("time_step").iloc[: pos + 1]
    return {
        "vehicle_id": int(vid),
        "observations": [
            {
                "time_step": float(r.time_step),
                "values": {k: (None if pd.isna(r[k]) else float(r[k])) for k in sensors},
            }
            for _, r in h.iterrows()
        ],
    }


def summary(p: dict) -> dict:
    obs = p["observations"]
    last = obs[-1]["values"]
    return {
        "readouts": len(obs),
        "first_time_step": obs[0]["time_step"],
        "last_time_step": obs[-1]["time_step"],
        "sensors": len(last),
        "missing_in_last_readout": sum(v is None for v in last.values()),
    }


def build(out: Path = OUT) -> dict:
    import joblib

    from scania.consolidated import SOURCES, vehicle_blocks
    from scania.diagnose import RAW, read_csv, read_parquet
    from scania.early_stopping import REFERENCE
    from scania.holdout_v1 import check_sources, reserved_ids

    if out.exists():
        raise FileExistsError(f"{out} exists; refusing to overwrite")
    import psutil

    from scania.consolidated import MIN_AVAILABLE_MB

    available = psutil.virtual_memory().available / 2**20
    if available < MIN_AVAILABLE_MB:
        raise MemoryError(f"Only {available:.0f} MB available; reserve is {MIN_AVAILABLE_MB} MB")
    before = check_sources(SOURCES)
    reserved = reserved_ids()
    chosen = choose(read_parquet(fc.PREP / "evaluation.parquet"), reserved)
    ids = set(chosen.vehicle_id)
    cols = list(joblib.load(REFERENCE)["columns"])
    sensors = sorted({c.split("__")[0] for c in cols if "__" in c})
    payloads = {}
    for vid, h in vehicle_blocks(read_csv(RAW / SOURCES[0], chunksize=25000), ids):
        row = chosen[chosen.vehicle_id == vid].iloc[0]
        payloads[int(vid)] = payload(vid, h, int(row.pos), sensors)
    if set(payloads) != ids:
        raise ValueError("Missing readouts for a demonstration vehicle")
    (out / "vehicles").mkdir(parents=True)
    vehicles = []
    for row in chosen.itertuples():
        p = payloads[int(row.vehicle_id)]
        path = out / "vehicles" / f"{int(row.vehicle_id)}.json"
        path.write_text(json.dumps(p), newline="\n")
        vehicles.append(
            {
                "vehicle_id": int(row.vehicle_id),
                "category": row.category,
                "category_label": CATEGORIES[row.category],
                "training_vehicle": True,
                **summary(p),
                "payload_sha256": sha256(path),
            }
        )
    manifest = {
        "purpose": "functional demonstration only, not a performance estimate",
        "notice": NOTICE,
        "rule": f"{PER_CATEGORY} vehicles per category from the development evaluation set, "
        f"seed {SEED}, readouts up to the evaluated instant, at most {MAX_OBSERVATIONS}",
        "source": "data/processed/scania-dev-consolidated/evaluation.parquet + train readouts",
        "reserved_vehicles": 0,
        "time_unit": "ANONYMIZED_STEP_NOT_HOURS",
        "vehicles": vehicles,
        "sources_unchanged_after": check_sources(SOURCES) == before,
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), newline="\n")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("cmd", choices=["build"])
    parser.add_argument("--out", type=Path, default=OUT)
    a = parser.parse_args(argv)
    m = build(a.out)
    keys = ("vehicle_id", "category", "readouts")
    print(json.dumps([{k: v[k] for k in keys} for v in m["vehicles"]], indent=1))


if __name__ == "__main__":
    main()
