"""Causal V1-schema preparation of an evaluation set (one evaluable instant per vehicle).

Same rules as the development evaluation set of scania.consolidated: target48, one instant
drawn uniformly among the instants with a determinable target (select_eval, seed 20261221),
V1 features (scania.data.features) on history[: pos + 1]; a vehicle without an evaluable
instant is excluded and counted. No observation is corrected or relabelled.

    python -m scania.holdout_v1 verify-dev     # development vehicles only (reproduction check)
    python -m scania.holdout_v1 prepare-holdout --confirm-final-evaluation

`verify-dev` rebuilds the rows of the development vehicles and checks that they are identical
to data/processed/scania-dev-consolidated (evaluation.parquet, features.parquet); it refuses
any reserved vehicle. `prepare-holdout` is the first reading of the reserved vehicles'
observations: it refuses to run before the freeze document, the dev check and the final model
exist, and refuses to overwrite. Never reads the official validation or test, nor the v2
holdout.parquet (the reserved IDs come from the v2 protocol.json).
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from scania import final_config as fc
from scania.consolidated import MEMORY_LIMIT_MB, MIN_AVAILABLE_MB, SOURCES, vehicle_blocks
from scania.construction import select_eval, sha256
from scania.data import features, target48
from scania.diagnose import RAW, read_csv, read_parquet, window_class

SOURCE_MANIFEST = Path("docs/scania-source-manifest.json")
ALL_CSV = (
    "train_operational_readouts.csv",
    "train_specifications.csv",
    "validation_operational_readouts.csv",
    "validation_specifications.csv",
    "test_operational_readouts.csv",
    "test_specifications.csv",
    "train_tte.csv",
    "validation_labels.csv",
    "test_labels.csv",
)


def eval_row(vid, h: pd.DataFrame, end: float, event: int, seed: int = fc.EVAL_SEED):
    """(evaluation row, feature dict) for one vehicle, or (None, None) if nothing is evaluable.

    Mirrors scania.consolidated.process_vehicle for the evaluation instant.
    """
    h = h.sort_values("time_step").reset_index(drop=True)
    if h.time_step.duplicated().any():
        raise ValueError("Duplicate readouts")
    times = h.time_step.to_numpy(dtype=float)
    y = [target48(float(t), end, event) for t in times]
    e = select_eval(y, vid, seed)
    if e is None:
        return None, None
    ev = {
        "vehicle_id": int(vid),
        "pos": e,
        "time_step": times[e],
        "target": y[e],
        "gap_to_repair": end - times[e] if event == 1 else np.nan,
        "window_class": window_class(end - times[e]) if event == 1 and y[e] == 1 else 0,
        "repaired": event,
        "readouts": len(h),
    }
    return ev, features(h.iloc[: e + 1])


def reserved_ids() -> set:
    return set(json.loads(fc.V2_PROTOCOL.read_text())["reserved_ids"])


def check_sources(names=ALL_CSV) -> dict:
    reference = {
        f["file"]: f["sha256"] for f in json.loads(SOURCE_MANIFEST.read_text())["files"]
    }
    digests = {n: sha256(RAW / n) for n in names}
    bad = [n for n in names if digests[n] != reference[n]]
    if bad:
        raise ValueError(f"Raw sources differ from the reference manifest: {bad}")
    return digests


def build(ids: set, labels: pd.DataFrame, chunks, seed: int = fc.EVAL_SEED):
    """Evaluation rows and features of `ids` (labels indexed by vehicle_id, ids only)."""
    if set(labels.index) != ids:
        raise ValueError("Labels must cover exactly the requested vehicles")
    rows, keys, values, columns, seen, excluded = [], [], [], None, set(), []
    peak = 0.0
    for number, (vid, h) in enumerate(vehicle_blocks(chunks, ids)):
        seen.add(int(vid))
        ev, feat = eval_row(
            vid,
            h,
            float(labels.at[vid, "length_of_study_time_step"]),
            int(labels.at[vid, "in_study_repair"]),
            seed,
        )
        if ev is None:
            excluded.append(int(vid))
            continue
        if columns is None:
            columns = list(feat)
        elif list(feat) != columns:
            raise ValueError("Feature columns differ across vehicles")
        rows.append(ev)
        keys.append((ev["vehicle_id"], ev["pos"], ev["time_step"]))
        values.append(np.fromiter(feat.values(), dtype=float, count=len(columns)))
        if number % 200 == 0:
            rss = psutil.Process().memory_info().rss / 2**20
            available = psutil.virtual_memory().available / 2**20
            peak = max(peak, rss)
            if rss > MEMORY_LIMIT_MB or available < MIN_AVAILABLE_MB:
                raise MemoryError(f"Stopped: rss {rss:.0f} MB, available {available:.0f} MB")
    if seen != ids:
        raise ValueError(f"{len(ids - seen)} requested vehicles without readouts")
    evaluation = pd.DataFrame(rows).sort_values("vehicle_id").reset_index(drop=True)
    feats = pd.concat(
        [
            pd.DataFrame(keys, columns=["vehicle_id", "pos", "time_step"]),
            pd.DataFrame(np.vstack(values), columns=columns),
        ],
        axis=1,
    )
    feats = feats.sort_values("vehicle_id").reset_index(drop=True)
    causal = bool(
        np.array_equal(feats.age.to_numpy(), feats.time_step.to_numpy())
        and np.array_equal(feats.history_count.to_numpy(), feats.pos.to_numpy() + 1.0)
    )
    if not causal:
        raise ValueError("A feature history extends beyond its instant")
    return evaluation, feats, {"excluded_no_evaluable_instant": excluded, "peak_rss_mb": peak}


def read_labels(ids: set) -> pd.DataFrame:
    labels = read_csv(RAW / "train_tte.csv")
    # Only the requested vehicles are kept, as soon as the file is read.
    labels = labels[labels.vehicle_id.isin(ids)].set_index("vehicle_id")
    if not labels.index.is_unique:
        raise ValueError("Duplicate labels")
    return labels


def dev_ids() -> set:
    labels = read_csv(RAW / "train_tte.csv", usecols=["vehicle_id"])
    return set(labels.vehicle_id) - reserved_ids()


def compare_dev(evaluation: pd.DataFrame, feats: pd.DataFrame, prep: Path = fc.PREP) -> dict:
    """Compare rebuilt rows with the frozen development preparation (identical expected)."""
    from scania.consolidated_run import load_rows

    ref_ev = read_parquet(prep / "evaluation.parquet").sort_values("vehicle_id")
    ref_ev = ref_ev.reset_index(drop=True)
    ev_cols = list(ref_ev.columns)
    same_ev = (
        list(evaluation.vehicle_id) == list(ref_ev.vehicle_id)
        and evaluation[ev_cols].astype(float).equals(ref_ev[ev_cols].astype(float))
    )
    import pyarrow.parquet as pq

    keys = pq.read_table(prep / "features.parquet", columns=["vehicle_id", "pos"]).to_pandas()
    index = pd.MultiIndex.from_frame(keys)
    where = index.get_indexer(pd.MultiIndex.from_frame(feats[["vehicle_id", "pos"]]))
    if (where < 0).any():
        return {"identical": False, "evaluation_identical": same_ev, "missing_feature_rows": True}
    cols = sorted(feats.columns[3:])
    ref = load_rows(prep / "features.parquet", cols, where)
    new = feats[cols].to_numpy(dtype=np.float64)
    same_values = bool(np.array_equal(new, ref, equal_nan=True))
    same_bits = bool(np.array_equal(new.view(np.uint64), ref.view(np.uint64)))
    return {
        "identical": bool(same_ev and same_values),
        "evaluation_identical": bool(same_ev),
        "features_identical_values_and_nan": same_values,
        "features_identical_bits": same_bits,
        "vehicles": len(evaluation),
        "feature_columns": len(cols),
    }


CODE = (
    "scania/holdout_v1.py",
    "scania/data.py",
    "scania/construction.py",
    "scania/consolidated.py",
    "scania/diagnose.py",
    "scania/final_config.py",
)


def code_sha() -> dict:
    return {f: sha256(Path(f)) for f in CODE}


def git_state() -> dict:
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True)
    dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True)
    return {"commit": commit.stdout.strip(), "dirty": bool(dirty.stdout.strip())}


def verify_dev(out: Path = fc.DEV_CHECK, prep: Path = fc.PREP) -> dict:
    if out.exists():
        raise FileExistsError(f"{out} exists; refusing to overwrite")
    before = check_sources()
    ids = dev_ids()
    if ids & reserved_ids():
        raise ValueError("Reserved vehicle in the development check")
    labels = read_labels(ids)
    chunks = read_csv(RAW / SOURCES[0], chunksize=25000)
    evaluation, feats, info = build(ids, labels, chunks)
    result = {
        "purpose": "reproduction check of scania.holdout_v1 on development vehicles only",
        "reserved_vehicles_used": 0,
        "requested_vehicles": len(ids),
        "excluded_no_evaluable_instant": info["excluded_no_evaluable_instant"],
        **compare_dev(evaluation, feats, prep),
        "peak_rss_mb_sampled": round(info["peak_rss_mb"]),
        "sources_sha256_before": before,
        "sources_unchanged_after": check_sources() == before,
        "git": git_state(),
        "code_sha256": code_sha(),
    }
    out.write_text(json.dumps(result, indent=2), newline="\n")
    print(json.dumps({k: v for k, v in result.items() if "sha256" not in k}, indent=1))
    return result


def holdout_ready(confirm: bool) -> None:
    """Refuse the first reading of reserved observations unless everything is frozen."""
    if not confirm:
        raise PermissionError("Pass --confirm-final-evaluation to read the reserved vehicles")
    if not fc.FREEZE_DOC.exists():
        raise PermissionError("Freeze document missing")
    if not fc.DEV_CHECK.exists() or not json.loads(fc.DEV_CHECK.read_text())["identical"]:
        raise PermissionError("Development reproduction check missing or failed")
    if not (fc.MODEL_DIR / "metadata.json").exists():
        raise PermissionError("Final model must be trained and saved first")
    if git_state()["dirty"]:
        raise PermissionError("Working tree not clean; commit the frozen code first")
    if fc.HOLDOUT_V1.exists():
        raise FileExistsError(f"{fc.HOLDOUT_V1} exists; refusing to overwrite")


def prepare_holdout(confirm: bool = False, out: Path = fc.HOLDOUT_V1) -> dict:
    holdout_ready(confirm)
    before = check_sources()
    ids = reserved_ids()
    if len(ids) != 3710:
        raise ValueError("Unexpected number of reserved vehicles")
    dev = set(read_parquet(fc.PREP / "evaluation.parquet", columns=["vehicle_id"]).vehicle_id)
    if ids & dev:
        raise ValueError("Reserved vehicle in the development set")
    labels = read_labels(ids)
    if set(labels.index) != ids:
        raise ValueError("Reserved IDs outside the official train labels")
    chunks = read_csv(RAW / SOURCES[0], chunksize=25000)
    evaluation, feats, info = build(ids, labels, chunks)
    out.mkdir(parents=True)
    evaluation.to_parquet(out / "evaluation.parquet", index=False)
    feats.to_parquet(out / "features.parquet", index=False)
    manifest = {
        "rules": {
            "vehicles": "the 3,710 reserved IDs of data/processed/scania-v2/protocol.json",
            "target": "scania.data.target48 (48 steps; undeterminable instants excluded)",
            "instant": f"scania.construction.select_eval, seed {fc.EVAL_SEED}",
            "features": "scania.data.features(history[: pos + 1])",
        },
        "vehicles": len(ids),
        "evaluated": len(evaluation),
        "positives": int(evaluation.target.sum()),
        "excluded_no_evaluable_instant": info["excluded_no_evaluable_instant"],
        "sources_sha256": before,
        "sources_unchanged_after": check_sources() == before,
        "outputs_sha256": {n: sha256(out / n) for n in ("evaluation.parquet", "features.parquet")},
        "git": git_state(),
        "peak_rss_mb_sampled": round(info["peak_rss_mb"]),
    }
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), newline="\n")
    print(json.dumps({k: manifest[k] for k in ("vehicles", "evaluated", "positives")}))
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("verify-dev")
    p = sub.add_parser("prepare-holdout")
    p.add_argument("--confirm-final-evaluation", action="store_true")
    a = parser.parse_args(argv)
    if a.cmd == "verify-dev":
        verify_dev()
    else:
        prepare_holdout(a.confirm_final_evaluation)


if __name__ == "__main__":
    main()
