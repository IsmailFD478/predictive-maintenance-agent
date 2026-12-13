"""Preparation for the consolidated comparison (LR / C1 / R) on the 19,840 allowed vehicles.

Protocol: docs/SCANIA_PROTOCOLE_CONSOLIDE.md (fixed before execution). This module only
prepares and checks; it trains nothing. Readouts are read in blocks of complete vehicles (the
file is sorted by vehicle). Reads the official train readouts and train_tte (read-only), the
reserved-ID list of the v2 protocol and the v1 training examples (consistency check only);
writes only into a new folder. Never reads the official validation, the official test or the
v2 holdout.
"""

from __future__ import annotations

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd
import psutil
from sklearn.model_selection import StratifiedKFold

from scania.construction import compare_l0, select_eval, select_l0, sha256
from scania.data import features, target48
from scania.diagnose import RAW, V1, V2, read_csv, read_parquet, window_class

EVAL_SEED = 20261221
FOLD_SEED = 20261220
FOLDS = 5
MEMORY_LIMIT_MB = 6000  # ceiling for the process
MIN_AVAILABLE_MB = 1500  # stop earlier if the machine runs short
SOURCE_MANIFEST = Path("docs/scania-source-manifest.json")
SOURCES = ("train_operational_readouts.csv", "train_tte.csv")


def vehicle_blocks(chunks, ids):
    """Yield (vehicle_id, history) for complete vehicles from a vehicle-sorted chunk stream."""
    carry = None
    last = -np.inf
    for chunk in chunks:
        c = chunk[chunk.vehicle_id.isin(ids)]
        if not c.vehicle_id.is_monotonic_increasing or (len(c) and c.vehicle_id.iloc[0] < last):
            raise ValueError("Readouts are not sorted by vehicle")
        if carry is not None:
            c = pd.concat([carry, c], ignore_index=True)
        if c.empty:
            carry = None
            continue
        last = c.vehicle_id.iloc[-1]
        tail = c.vehicle_id == last
        carry = c[tail]
        yield from c[~tail].groupby("vehicle_id", sort=True)
    if carry is not None and len(carry):
        yield carry.vehicle_id.iloc[0], carry


def process_vehicle(vid, h, end, event, eval_seed=EVAL_SEED):
    """L0 instants, one evaluation instant and the features they need (history[: pos + 1])."""
    h = h.sort_values("time_step").reset_index(drop=True)
    if h.time_step.duplicated().any():
        raise ValueError("Duplicate readouts")
    times = h.time_step.to_numpy(dtype=float)
    y = [target48(float(t), end, event) for t in times]
    positions = [int(p) for p in select_l0(len(h))]
    kept = [p for p in positions if y[p] is not None]
    inst = [
        {
            "vehicle_id": int(vid),
            "pos": p,
            "time_step": times[p],
            "target": y[p] if y[p] is not None else pd.NA,
            "included": y[p] is not None,
            "weight": 1 / len(kept) if y[p] is not None else 0.0,
            "is_last_readout": p == len(h) - 1,
        }
        for p in positions
    ]
    e = select_eval(y, vid, eval_seed)
    ev = None
    if e is not None:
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
    needed = sorted(set(kept) | ({e} if e is not None else set()))
    feats = [(int(vid), p, times[p], features(h.iloc[: p + 1])) for p in needed]
    return inst, ev, feats


def assign_folds(vehicles: pd.Series, stratum: pd.Series, k=FOLDS, seed=FOLD_SEED) -> pd.Series:
    v = np.sort(vehicles.to_numpy())
    s = stratum.reindex(v).fillna(0).astype(int).to_numpy()
    fold = np.full(len(v), -1)
    for f, (_, idx) in enumerate(StratifiedKFold(k, shuffle=True, random_state=seed).split(v, s)):
        fold[idx] = f
    return pd.Series(fold, index=pd.Index(v, name="vehicle_id"), name="fold")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("data/processed/scania-dev-consolidated"))
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    reference_sha = {
        f["file"]: f["sha256"] for f in json.loads(SOURCE_MANIFEST.read_text())["files"]
    }
    source_sha = {n: sha256(RAW / n) for n in SOURCES}
    if any(source_sha[n] != reference_sha[n] for n in SOURCES):
        raise ValueError("Raw source differs from the reference manifest")
    labels = read_csv(RAW / "train_tte.csv")
    reserved = set(json.loads((V2 / "protocol.json").read_text())["reserved_ids"])
    if not reserved <= set(labels.vehicle_id):
        raise ValueError("Reserved IDs outside the official train")
    allowed = labels[~labels.vehicle_id.isin(reserved)].set_index("vehicle_id")
    ids = set(allowed.index)
    if ids & reserved:
        raise ValueError("Holdout vehicle in the development pool")
    instants, evaluation, keys, rows, columns, peak, readouts = [], [], [], [], None, 0.0, 0
    chunks = read_csv(RAW / SOURCES[0], chunksize=25000)
    for number, (vid, h) in enumerate(vehicle_blocks(chunks, ids)):
        inst, ev, feats = process_vehicle(
            vid,
            h,
            float(allowed.at[vid, "length_of_study_time_step"]),
            int(allowed.at[vid, "in_study_repair"]),
        )
        instants += inst
        if ev:
            evaluation.append(ev)
        for v, p, t, row in feats:
            if columns is None:
                columns = list(row)
            elif list(row) != columns:
                raise ValueError("Feature columns differ across vehicles")
            keys.append((v, p, t))
            rows.append(np.fromiter(row.values(), dtype=float, count=len(columns)))
        readouts += len(h)
        if number % 200 == 0:
            rss = psutil.Process().memory_info().rss / 2**20
            available = psutil.virtual_memory().available / 2**20
            peak = max(peak, rss)
            if number % 2000 == 0:
                print(
                    "vehicles",
                    number,
                    "rss_mb",
                    round(rss),
                    "available_mb",
                    round(available),
                    flush=True,
                )
            if rss > MEMORY_LIMIT_MB or available < MIN_AVAILABLE_MB:
                raise MemoryError(f"Stopped: rss {rss:.0f} MB, available {available:.0f} MB")
    inst = pd.DataFrame(instants)
    inst["target"] = inst.target.astype("Int8")
    seen = set(inst.vehicle_id)
    if seen != ids:
        raise ValueError(f"{len(ids - seen)} allowed vehicles without readouts")
    feats = pd.concat(
        [
            pd.DataFrame(keys, columns=["vehicle_id", "pos", "time_step"]),
            pd.DataFrame(np.vstack(rows), columns=columns),
        ],
        axis=1,
    )
    del rows
    evaluation = pd.DataFrame(evaluation).sort_values("vehicle_id").reset_index(drop=True)
    causal = bool(
        np.array_equal(feats.age.to_numpy(), feats.time_step.to_numpy())
        and np.array_equal(feats.history_count.to_numpy(), feats.pos.to_numpy() + 1.0)
    )
    if not causal:
        raise ValueError("A feature history extends beyond its instant")
    # Consistency: L0 on the 5,000 v1 vehicles must reproduce data/processed/scania/train.parquet.
    reference = read_parquet(V1 / "train.parquet")
    v1_ids = set(reference.vehicle_id)
    l0 = inst[inst.included & inst.vehicle_id.isin(v1_ids)].sort_values(["vehicle_id", "pos"])
    l0 = l0[["vehicle_id", "pos", "target", "weight"]].merge(
        feats, on=["vehicle_id", "pos"], how="left", validate="one_to_one"
    )
    v1_check = compare_l0(l0, reference)
    del reference, l0
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "v1_check.json").write_text(json.dumps(v1_check, indent=2), newline="\n")
    if not v1_check["identical"]:
        raise SystemExit(f"L0 does not reproduce v1 train.parquet: {v1_check}")
    # Freeze the evaluation set, then the folds (stratified on the evaluation target).
    evaluation.to_parquet(args.out / "evaluation.parquet", index=False)
    eval_sha = sha256(args.out / "evaluation.parquet")
    folds = assign_folds(pd.Series(sorted(ids)), evaluation.set_index("vehicle_id").target)
    folds.reset_index().to_csv(args.out / "folds.csv", index=False, lineterminator="\n")
    inst["fold"] = inst.vehicle_id.map(folds).astype(int)
    evaluation["fold"] = evaluation.vehicle_id.map(folds).astype(int)
    if not folds.index.is_unique or (folds < 0).any():
        raise ValueError("Invalid folds")
    for f in range(FOLDS):
        learn = set(inst.vehicle_id[inst.included & (inst.fold != f)])
        if learn & set(evaluation.vehicle_id[evaluation.fold == f]):
            raise ValueError("Evaluated vehicle in its own training set")
    inst.to_parquet(args.out / "instants.parquet", index=False)
    feats.to_parquet(args.out / "features.parquet", index=False)
    tr = inst[inst.included]
    y = tr.target.astype(float)
    no_eval = sorted(ids - set(evaluation.vehicle_id))
    no_train = sorted(ids - set(tr.vehicle_id))
    evaluation["is_v1"] = evaluation.vehicle_id.isin(v1_ids)
    evaluation["age_quartile"] = pd.qcut(evaluation.time_step, 4, labels=False)

    def counts(d):
        return {
            "vehicles": len(d),
            "positives": int(d.target.sum()),
            "rate": float(d.target.mean()),
        }

    quality = {
        "protocol": "docs/SCANIA_PROTOCOLE_CONSOLIDE.md",
        "allowed_vehicles": len(ids),
        "reserved_excluded": len(reserved),
        "readouts": readouts,
        "folds_sha256": sha256(args.out / "folds.csv"),
        "evaluation": {
            **counts(evaluation),
            "sha256": eval_sha,
            "vehicles_without_evaluable_instant": no_eval,
            "positives_by_window_class": {
                str(k): int(v)
                for k, v in evaluation[evaluation.target == 1]
                .window_class.value_counts()
                .sort_index()
                .items()
            },
            "instant_is_last_readout": int((evaluation.pos == evaluation.readouts - 1).sum()),
            "age_quartile_bounds": [
                float(q) for q in evaluation.time_step.quantile([0, 0.25, 0.5, 0.75, 1])
            ],
            "per_age_quartile": {str(q): counts(d) for q, d in evaluation.groupby("age_quartile")},
            "v1_vehicles": counts(evaluation[evaluation.is_v1]),
            "other_vehicles": counts(evaluation[~evaluation.is_v1]),
            "per_fold": {
                str(f): {
                    **counts(d),
                    "positives_by_window_class": {
                        str(k): int(v)
                        for k, v in d[d.target == 1]
                        .window_class.value_counts()
                        .sort_index()
                        .items()
                    },
                }
                for f, d in evaluation.groupby("fold")
            },
        },
        "training_l0": {
            "examples": len(tr),
            "positives": int(y.sum()),
            "positive_rate": float(y.mean()),
            "positive_rate_weighted": float(np.average(y, weights=tr.weight)),
            "excluded_censored": int((~inst.included).sum()),
            "vehicles_with_examples": int(tr.vehicle_id.nunique()),
            "vehicles_without_examples": no_train,
            "vehicles_with_positive": int(tr.groupby("vehicle_id").target.max().sum()),
            "learning_set_per_fold": {
                str(f): {
                    "examples": int((tr.fold != f).sum()),
                    "vehicles": int(tr.vehicle_id[tr.fold != f].nunique()),
                    "positives": int(tr.target[tr.fold != f].sum()),
                }
                for f in range(FOLDS)
            },
        },
        "v1_consistency_check": v1_check,
        "features_end_at_instant": causal,
        "evaluated_vehicles_in_their_training_set": 0,
        "feature_rows": len(feats),
        "feature_columns": len(columns),
        "peak_rss_mb_sampled": round(peak),
    }
    (args.out / "quality.json").write_text(json.dumps(quality, indent=2), newline="\n")
    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    manifest = {
        "git_commit": git,
        "rules": {
            "population": "train_tte vehicles minus the 3,710 reserved IDs "
            "of scania-v2/protocol.json",
            "training": "L0: at most 8 evenly spaced readouts (first and last), censored excluded, "
            "weight 1 / included instants of the vehicle",
            "evaluation": "one readout per vehicle, uniform among evaluable targets, "
            "rng([20261221, vehicle_id]); frozen before folds and fits",
            "folds": "StratifiedKFold(5, shuffle, 20261220) on the evaluation target "
            "(vehicle without evaluable instant counted as 0)",
            "target": "scania.data.target48",
            "features": "scania.data.features on history[: pos + 1]",
        },
        "sources_sha256": {**source_sha, "train.parquet (v1 check)": sha256(V1 / "train.parquet")},
        "outputs_sha256": {
            p.name: sha256(p) for p in sorted(args.out.iterdir()) if p.name != "manifest.json"
        },
        "not_read": ["official validation", "official test", "v2 holdout"],
    }
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), newline="\n")
    print(json.dumps(quality, indent=1))


if __name__ == "__main__":
    main()
