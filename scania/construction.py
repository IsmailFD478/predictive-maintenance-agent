"""Preparation for the training-instant selection experiment (L0 vs L1).

Protocol: docs/SCANIA_PROTOCOLE_CONSTRUCTION.md (fixed before execution). This module only
prepares and checks: it trains nothing. It reads the official train readouts and train_tte
(read-only), the v1 vehicles and folds, and writes only into a new output folder. It never
reads the official validation, the official test or the v2 holdout.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from pathlib import Path

import numpy as np
import pandas as pd

from scania.data import features, target48
from scania.diagnose import RAW, V1, V2, read_csv, read_parquet, window_class

MAX_INSTANTS = 8
L1_SEEDS = (1, 2, 3)
EVAL_SEED = 20261218
FOLDS_FILE = Path("reports/scania-dev-folds-v1.csv")
SOURCE_MANIFEST = Path("docs/scania-source-manifest.json")
SOURCES = ("train_operational_readouts.csv", "train_tte.csv")
RULES = ("L0",) + tuple(f"L1_s{s}" for s in L1_SEEDS)


def select_l0(n: int) -> np.ndarray:
    """v1 rule (scania/data.py): at most 8 evenly spaced positions, first and last included."""
    return np.unique(np.linspace(0, n - 1, min(MAX_INSTANTS, n), dtype=int))


def select_l1(n: int, seed: int, vehicle_id: int) -> np.ndarray:
    """At most 8 positions drawn uniformly without replacement; per-vehicle reproducible."""
    rng = np.random.default_rng([seed, int(vehicle_id)])
    return np.sort(rng.choice(n, size=min(MAX_INSTANTS, n), replace=False))


def select_eval(targets: list, vehicle_id: int, seed: int = EVAL_SEED):
    """One position drawn uniformly among positions with an evaluable target, else None."""
    evaluable = [i for i, y in enumerate(targets) if y is not None]
    if not evaluable:
        return None
    rng = np.random.default_rng([seed, int(vehicle_id)])
    return evaluable[int(rng.integers(len(evaluable)))]


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def build(frame: pd.DataFrame, labels: pd.DataFrame):
    """Instants of every rule, evaluation instants and causal features (union, computed once)."""
    lab = labels.set_index("vehicle_id")
    instants, evaluation, feat_keys, feat_rows, columns = [], [], [], [], None
    for number, (vid, h) in enumerate(frame.groupby("vehicle_id", sort=True)):
        if number % 500 == 0:
            print("vehicles", number, flush=True)
        h = h.sort_values("time_step").reset_index(drop=True)
        end, event = (
            float(lab.at[vid, "length_of_study_time_step"]),
            int(lab.at[vid, "in_study_repair"]),
        )
        times = h.time_step.to_numpy(dtype=float)
        y = [target48(float(t), end, event) for t in times]
        needed = set()
        plan = {"L0": select_l0(len(h))}
        plan.update({f"L1_s{s}": select_l1(len(h), s, vid) for s in L1_SEEDS})
        for rule, positions in plan.items():
            kept = [int(p) for p in positions if y[p] is not None]
            for p in positions:
                p = int(p)
                ok = y[p] is not None
                instants.append(
                    {
                        "vehicle_id": int(vid),
                        "rule": rule,
                        "pos": p,
                        "time_step": times[p],
                        "target": y[p] if ok else pd.NA,
                        "included": ok,
                        "weight": 1 / len(kept) if ok else 0.0,
                        "is_last_readout": p == len(h) - 1,
                    }
                )
            needed.update(kept)
        e = select_eval(y, vid)
        if e is not None:
            evaluation.append(
                {
                    "vehicle_id": int(vid),
                    "pos": e,
                    "time_step": times[e],
                    "target": y[e],
                    "gap_to_repair": end - times[e] if event == 1 else np.nan,
                    "window_class": window_class(end - times[e]) if event == 1 and y[e] == 1 else 0,
                    "readouts": len(h),
                }
            )
            needed.add(e)
        for p in sorted(needed):
            row = features(h.iloc[: p + 1])
            if columns is None:
                columns = list(row)
            elif list(row) != columns:
                raise ValueError("Feature columns differ across vehicles")
            feat_keys.append((int(vid), p, times[p]))
            feat_rows.append(np.fromiter(row.values(), dtype=float, count=len(columns)))
    feats = pd.DataFrame(np.vstack(feat_rows), columns=columns)
    keys = pd.DataFrame(feat_keys, columns=["vehicle_id", "pos", "time_step"])
    feats = pd.concat([keys, feats], axis=1)
    inst = pd.DataFrame(instants)
    inst["target"] = inst.target.astype("Int8")
    return inst, pd.DataFrame(evaluation), feats


def training_frame(inst: pd.DataFrame, feats: pd.DataFrame, rule: str) -> pd.DataFrame:
    """Training examples of one rule, in v1 row order (vehicle, then position)."""
    rows = inst[(inst.rule == rule) & inst.included].sort_values(["vehicle_id", "pos"])
    out = rows[["vehicle_id", "pos", "target", "weight"]].merge(
        feats, on=["vehicle_id", "pos"], how="left", validate="one_to_one"
    )
    if out[feats.columns[3:]].shape[0] != len(rows):
        raise ValueError("Missing features")
    return out


def compare_l0(l0: pd.DataFrame, reference: pd.DataFrame) -> dict:
    """Exact comparison with data/processed/scania/train.parquet (values and NaN places)."""
    report = {"rows_l0": len(l0), "rows_reference": len(reference)}
    cand = l0.drop(columns="pos").copy()
    cand["target"] = cand.target.astype("int64")
    if set(cand.columns) != set(reference.columns):
        report["columns_only_l0"] = sorted(set(cand.columns) - set(reference.columns))
        report["columns_only_reference"] = sorted(set(reference.columns) - set(cand.columns))
        report["identical"] = False
        return report
    cand = cand[list(reference.columns)].reset_index(drop=True)
    ref = reference.reset_index(drop=True)
    report["same_column_order"] = True
    if len(cand) != len(ref):
        report["identical"] = False
        return report
    a, b = cand.to_numpy(dtype=float), ref.to_numpy(dtype=float)
    nan_a, nan_b = np.isnan(a), np.isnan(b)
    report["nan_mismatches"] = int((nan_a != nan_b).sum())
    report["value_mismatches"] = int(((a != b) & ~nan_a & ~nan_b).sum())
    report["max_abs_diff"] = float(np.nanmax(np.abs(np.where(nan_a | nan_b, 0, a - b))))
    report["identical"] = report["nan_mismatches"] == 0 and report["value_mismatches"] == 0
    return report


def check_folds(inst: pd.DataFrame, evaluation: pd.DataFrame, folds: pd.Series) -> dict:
    """Each vehicle keeps one fold in every variant; no evaluated vehicle trains its model."""
    out = {
        "vehicles_in_folds": int(folds.size),
        "folds_unique_per_vehicle": bool(folds.index.is_unique),
    }
    for rule in RULES:
        rows = inst[(inst.rule == rule) & inst.included]
        for f in sorted(folds.unique()):
            learn = set(rows.vehicle_id[rows.vehicle_id.map(folds) != f])
            held = set(evaluation.vehicle_id[evaluation.vehicle_id.map(folds) == f])
            if learn & held:
                raise ValueError(f"Vehicle of fold {f} used to train its own model ({rule})")
    if inst.vehicle_id.map(folds).isna().any() or evaluation.vehicle_id.map(folds).isna().any():
        raise ValueError("Vehicle without fold")
    out["evaluated_vehicles_in_their_training_set"] = 0
    return out


def rates(df: pd.DataFrame, weighted: bool) -> dict:
    y = df.target.astype(float)
    r = {
        "examples": len(df),
        "vehicles": int(df.vehicle_id.nunique()),
        "positives": int(y.sum()),
        "positive_rate": float(y.mean()),
    }
    if weighted:
        r["positive_rate_weighted"] = float(np.average(y, weights=df.weight))
        r["vehicles_with_positive"] = int(df.groupby("vehicle_id").target.max().sum())
    return r


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("data/processed/scania-construction"))
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    reference_sha = {
        f["file"]: f["sha256"] for f in json.loads(SOURCE_MANIFEST.read_text())["files"]
    }
    source_sha = {name: sha256(RAW / name) for name in SOURCES}
    if any(source_sha[n] != reference_sha[n] for n in SOURCES):
        raise ValueError("Raw source differs from the reference manifest")
    reference = read_parquet(V1 / "train.parquet")
    folds = pd.read_csv(FOLDS_FILE).set_index("vehicle_id").fold
    ids = set(reference.vehicle_id)
    reserved = set(json.loads((V2 / "protocol.json").read_text())["reserved_ids"])
    labels = read_csv(RAW / "train_tte.csv")
    if set(folds.index) != ids or ids & reserved or not ids <= set(labels.vehicle_id):
        raise ValueError("Vehicles must be the 5,000 v1 train vehicles, outside the holdout")
    labels = labels[labels.vehicle_id.isin(ids)]
    pieces = [c[c.vehicle_id.isin(ids)] for c in read_csv(RAW / SOURCES[0], chunksize=25000)]
    frame = pd.concat(pieces, ignore_index=True)
    if frame.duplicated(["vehicle_id", "time_step"]).any():
        raise ValueError("Duplicate readouts")
    inst, evaluation, feats = build(frame, labels)
    args.out.mkdir(parents=True, exist_ok=True)
    l0 = training_frame(inst, feats, "L0")
    check = compare_l0(l0, reference)
    (args.out / "l0_check.json").write_text(
        json.dumps(check, indent=2), newline="\n", encoding="utf-8"
    )
    if not check["identical"]:
        raise SystemExit(f"L0 does not reproduce train.parquet: {check}")
    causal = bool(
        np.array_equal(feats.age.to_numpy(), feats.time_step.to_numpy())
        and np.array_equal(feats.history_count.to_numpy(), feats.pos.to_numpy() + 1.0)
    )
    if not causal:
        raise ValueError("A feature history extends beyond its instant")
    evaluation["fold"] = evaluation.vehicle_id.map(folds).astype(int)
    inst["fold"] = inst.vehicle_id.map(folds).astype(int)
    fold_check = check_folds(inst, evaluation, folds)
    # Freeze the evaluation set before any fit.
    evaluation.to_parquet(args.out / "evaluation.parquet", index=False)
    inst.to_parquet(args.out / "instants.parquet", index=False)
    feats.to_parquet(args.out / "features.parquet", index=False)
    excluded = sorted(ids - set(evaluation.vehicle_id))
    excluded_labels = labels.set_index("vehicle_id").loc[excluded]
    per_fold = evaluation.groupby("fold").agg(
        vehicles=("vehicle_id", "size"), positives=("target", "sum"), rate=("target", "mean")
    )
    quality = {
        "protocol": "docs/SCANIA_PROTOCOLE_CONSTRUCTION.md",
        "readouts": len(frame),
        "vehicles": len(ids),
        "evaluation": {
            **rates(evaluation, weighted=False),
            "excluded_vehicles_no_evaluable_instant": len(excluded),
            "excluded_vehicles_repaired": int(excluded_labels.in_study_repair.sum()),
            "positives_by_window_class": {
                str(k): int(v)
                for k, v in evaluation[evaluation.target == 1]
                .window_class.value_counts()
                .sort_index()
                .items()
            },
            "instant_is_last_readout": int((evaluation.pos == evaluation.readouts - 1).sum()),
            "median_age": float(evaluation.time_step.median()),
            "per_fold": {
                str(f): {
                    "vehicles": int(r.vehicles),
                    "positives": int(r.positives),
                    "rate": float(r.rate),
                }
                for f, r in per_fold.iterrows()
            },
        },
        "training_rules": {},
        "l0_check": check,
        "features_end_at_instant": causal,
        "fold_check": fold_check,
        "feature_rows": len(feats),
        "feature_columns": len(feats.columns) - 3,
    }
    for rule in RULES:
        sel = inst[inst.rule == rule]
        tf = sel[sel.included]
        quality["training_rules"][rule] = {
            **rates(tf, weighted=True),
            "instants_selected": len(sel),
            "excluded_censored": int((~sel.included).sum()),
            "vehicles_with_last_readout_included": int(tf[tf.is_last_readout].vehicle_id.nunique()),
            "positives_by_window_class": {
                str(k): int(v)
                for k, v in tf[tf.target == 1]
                .merge(labels[["vehicle_id", "length_of_study_time_step"]], on="vehicle_id")
                .pipe(lambda d: (d.length_of_study_time_step - d.time_step).map(window_class))
                .value_counts()
                .sort_index()
                .items()
            },
        }
    files = {p.name: sha256(p) for p in sorted(args.out.glob("*.parquet"))}
    (args.out / "quality.json").write_text(
        json.dumps(quality, indent=2), newline="\n", encoding="utf-8"
    )
    files["quality.json"] = sha256(args.out / "quality.json")
    files["l0_check.json"] = sha256(args.out / "l0_check.json")
    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    manifest = {
        "git_commit": git,
        "rules": {
            "L0": "at most 8 evenly spaced readouts (np.linspace, first and last), v1 rule",
            "L1": "at most 8 readouts drawn uniformly without replacement, rng([seed, vehicle_id])",
            "evaluation": "one readout per vehicle, uniform among evaluable targets, "
            "rng([20261218, vehicle_id])",
            "target": "scania.data.target48 (repaired: 1 if repair within 48 steps; "
            "not repaired: 0 if >= 48 steps follow-up remain, else excluded)",
            "features": "scania.data.features on history[: pos + 1]",
            "weights": "1 / number of included instants of the vehicle, per rule",
        },
        "seeds": {"L1": list(L1_SEEDS), "evaluation": EVAL_SEED},
        "sources_sha256": {
            **source_sha,
            FOLDS_FILE.name: sha256(FOLDS_FILE),
            "train.parquet (L0 check)": sha256(V1 / "train.parquet"),
        },
        "outputs_sha256": files,
        "not_read": ["official validation", "official test", "v2 holdout"],
    }
    (args.out / "manifest.json").write_text(
        json.dumps(manifest, indent=2), newline="\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: quality[k]
                for k in (
                    "evaluation",
                    "training_rules",
                    "l0_check",
                    "features_end_at_instant",
                    "fold_check",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
