"""C0 (v1, internal row-wise early stopping) vs C1 (no early stopping, 100 iterations).

Protocol fixed beforehand in docs/SCANIA_PROTOCOLE_ARRET_PRECOCE.md. Same v1 examples,
columns and weights; 5 vehicle-grouped folds on the 5,000 v1 vehicles; out-of-fold (OOF)
predictions; one non-decisional control on the official validation. Never reads the official
test nor the v2 holdout, never writes under data/, saves no model, registers nothing.
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"
import argparse
import hashlib
import json
import subprocess
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import StratifiedKFold
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits

from scania.diagnose import RAW, V1, V2, read_csv, read_parquet
from scania.train import DROP

SEEDS = (42, 1, 2, 3, 4)
FOLDS = 5
FOLD_SEED = 20261216
BOOTSTRAP = 1000
BOOTSTRAP_SEED = 20261217
CONTROL_SEED = 42
REFERENCE = Path("artifacts/scania/gradient.joblib")
REFERENCE_SHA256 = "c78adf5a9dbe49cc8f2a7c882c4d8a9418b1bd80933500393319f9d8a3bd2d8a"
EXPERIMENT = "scania-risk48-early-stopping"


def model(config: str, seed: int):
    """v1 'gradient' candidate; C1 only switches off internal early stopping."""
    if config not in ("C0", "C1"):
        raise ValueError(config)
    return make_pipeline(
        SimpleImputer(keep_empty_features=True),
        HistGradientBoostingClassifier(
            max_iter=100,
            max_leaf_nodes=15,
            l2_regularization=1,
            random_state=seed,
            class_weight="balanced",
            early_stopping="auto" if config == "C0" else False,
        ),
    )


def assign_folds(vehicles: pd.DataFrame, k=FOLDS, seed=FOLD_SEED) -> pd.Series:
    """Vehicle -> fold, stratified on 'vehicle has a positive example'."""
    v = vehicles.sort_values("vehicle_id").reset_index(drop=True)
    fold = np.full(len(v), -1)
    skf = StratifiedKFold(n_splits=k, shuffle=True, random_state=seed)
    for f, (_, idx) in enumerate(skf.split(v.vehicle_id, v.has_positive)):
        fold[idx] = f
    return pd.Series(fold, index=v.vehicle_id, name="fold")


def wap(y, p, w):
    return float(average_precision_score(y, p, sample_weight=w))


def vehicle_bootstrap(groups, y, w, c0: dict, c1: dict, n=BOOTSTRAP, seed=BOOTSTRAP_SEED):
    """CI of mean_s[AP(C1,s) - AP(C0,s)], resampling whole vehicles (same draw for all seeds)."""
    rng = np.random.default_rng(seed)
    codes, uniq = pd.factorize(groups)
    rows = [np.flatnonzero(codes == i) for i in range(len(uniq))]
    deltas = []
    for _ in range(n):
        pick = rng.integers(0, len(rows), len(rows))
        i = np.concatenate([rows[j] for j in pick])
        if y[i].sum() == 0:
            continue
        deltas.append(np.mean([wap(y[i], c1[s][i], w[i]) - wap(y[i], c0[s][i], w[i]) for s in c0]))
    lo, hi = np.percentile(deltas, [2.5, 97.5])
    point = float(np.mean([wap(y, c1[s], w) - wap(y, c0[s], w) for s in c0]))
    verdict = "C1_better" if lo > 0 else "C1_worse" if hi < 0 else "inconclusive"
    return {
        "point": point,
        "ci95": [float(lo), float(hi)],
        "resamples": len(deltas),
        "verdict": verdict,
    }


def paired_vehicle_delta(y, a, b, n=BOOTSTRAP, seed=BOOTSTRAP_SEED):
    """Official validation: one row per vehicle, AP(b) - AP(a)."""
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum():
            d.append(average_precision_score(y[i], b[i]) - average_precision_score(y[i], a[i]))
    lo, hi = np.percentile(d, [2.5, 97.5])
    return {
        "point": float(average_precision_score(y, b) - average_precision_score(y, a)),
        "ci95": [float(lo), float(hi)],
    }


def fit_predict(config, seed, tr, te, cols):
    m = model(config, seed)
    m.fit(tr[cols], tr.target, histgradientboostingclassifier__sample_weight=tr.weight.to_numpy())
    est = m.steps[-1][1]
    return m.predict_proba(te[cols])[:, 1], int(est.n_iter_), bool(est.do_early_stopping_)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-early-stopping"))
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    if hashlib.sha256(REFERENCE.read_bytes()).hexdigest() != REFERENCE_SHA256:
        raise ValueError("Reference v1 model differs from the registered artifact")
    import mlflow

    ref = joblib.load(REFERENCE)
    tr = read_parquet(V1 / "train.parquet")
    cols = list(ref["columns"])
    if sorted(set(tr.columns) - set(DROP)) != cols:
        raise ValueError("Training columns differ from the registered v1 schema")
    train_ids = set(read_csv(RAW / "train_tte.csv", usecols=["vehicle_id"]).vehicle_id)
    reserved = set(json.loads((V2 / "protocol.json").read_text())["reserved_ids"])
    ids = set(tr.vehicle_id)
    if not ids <= train_ids or ids & reserved:
        raise ValueError("Experiment vehicles must be official train vehicles outside the holdout")
    vehicles = tr.groupby("vehicle_id").target.max().rename("has_positive").reset_index()
    folds = assign_folds(vehicles)
    tr["fold"] = tr.vehicle_id.map(folds).to_numpy()
    args.out.mkdir(parents=True, exist_ok=True)
    folds.reset_index().to_csv(args.out / "folds.csv", index=False, lineterminator="\n")
    y, w, g = tr.target.to_numpy(), tr.weight.to_numpy(), tr.vehicle_id.to_numpy()
    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    mlflow.set_tracking_uri(args.uri)
    mlflow.set_experiment(EXPERIMENT)
    oof = {"C0": {s: np.full(len(tr), np.nan) for s in SEEDS}, "C1": {}}
    fits, t0 = [], time.perf_counter()

    def run_fold(config, seed, f):
        learn, held = tr[tr.fold != f], tr[tr.fold == f]
        start = time.perf_counter()
        p, n_iter, es = fit_predict(config, seed, learn, held, cols)
        fits.append(
            {
                "config": config,
                "seed": seed,
                "fold": int(f),
                "n_iter": n_iter,
                "early_stopping_active": es,
                "seconds": round(time.perf_counter() - start, 1),
                "fold_ap_weighted": wap(held.target, p, held.weight),
            }
        )
        print(fits[-1], flush=True)
        return p

    with threadpool_limits(2):
        for s in SEEDS:
            for f in range(FOLDS):
                oof["C0"][s][(tr.fold == f).to_numpy()] = run_fold("C0", s, f)
        c1 = np.full(len(tr), np.nan)
        for f in range(FOLDS):
            c1[(tr.fold == f).to_numpy()] = run_fold("C1", SEEDS[0], f)
        mask0 = (tr.fold == 0).to_numpy()
        invariance = {}
        for s in SEEDS[1:]:
            invariance[str(s)] = float(np.max(np.abs(run_fold("C1", s, 0) - c1[mask0])))
        invariant = all(v == 0 for v in invariance.values())
        if invariant:
            oof["C1"] = {s: c1 for s in SEEDS}
        else:  # fallback fixed in the protocol: fit every seed on every fold
            oof["C1"][SEEDS[0]] = c1
            for s in SEEDS[1:]:
                p = np.full(len(tr), np.nan)
                for f in range(FOLDS):
                    p[(tr.fold == f).to_numpy()] = run_fold("C1", s, f)
                oof["C1"][s] = p
        per_seed = {}
        for cfg in ("C0", "C1"):
            for s in SEEDS:
                p = oof[cfg][s]
                per_seed[f"{cfg}_seed{s}"] = {
                    "oof_ap_weighted": wap(y, p, w),
                    "oof_roc_auc_weighted": float(roc_auc_score(y, p, sample_weight=w)),
                }
        primary = vehicle_bootstrap(g, y, w, oof["C0"], oof["C1"])
        seed_deltas = {
            str(s): per_seed[f"C1_seed{s}"]["oof_ap_weighted"]
            - per_seed[f"C0_seed{s}"]["oof_ap_weighted"]
            for s in SEEDS
        }
        # Single non-decisional control on the official validation (model fixed beforehand).
        va = read_parquet(V1 / "validation.parquet")
        yv = va.target.to_numpy()
        start = time.perf_counter()
        pv, n_iter, es = fit_predict("C1", CONTROL_SEED, tr, va, cols)
        ref_p = ref["model"].predict_proba(va[cols])[:, 1]
        control = {
            "model": f"C1, random_state={CONTROL_SEED}, fitted on the 5,000 v1 vehicles",
            "reference": "registered v1 model (C0, seed 42)",
            "n_iter": n_iter,
            "seconds": round(time.perf_counter() - start, 1),
            "c1_validation_ap": float(average_precision_score(yv, pv)),
            "c1_validation_roc_auc": float(roc_auc_score(yv, pv)),
            "v1_validation_ap": float(average_precision_score(yv, ref_p)),
            "v1_validation_roc_auc": float(roc_auc_score(yv, ref_p)),
            "delta_ap_c1_minus_v1": paired_vehicle_delta(yv, ref_p, pv),
            "decisional": False,
        }
    ap = {c: [per_seed[f"{c}_seed{s}"]["oof_ap_weighted"] for s in SEEDS] for c in ("C0", "C1")}
    summary = {
        "protocol": "docs/SCANIA_PROTOCOLE_ARRET_PRECOCE.md (commit 4680deb)",
        "git_commit": git,
        "vehicles": len(ids),
        "examples": len(tr),
        "positive_examples": int(y.sum()),
        "vehicles_with_positive": int(vehicles.has_positive.sum()),
        "fold_sizes_vehicles": {
            str(k): int(v) for k, v in folds.value_counts().sort_index().items()
        },
        "c1_seed_invariance_fold0_max_abs_diff": invariance,
        "c1_seed_invariant": invariant,
        "per_seed": per_seed,
        "seed_variability_descriptive": {
            c: {
                "min": min(v),
                "max": max(v),
                "mean": float(np.mean(v)),
                "sd": float(np.std(v, ddof=1)),
            }
            for c, v in ap.items()
        },
        "delta_ap_by_seed_descriptive": seed_deltas,
        "primary_delta_mean_over_seeds_vehicle_bootstrap": primary,
        "validation_control": control,
        "fits": fits,
        "total_seconds": round(time.perf_counter() - t0, 1),
        "official_test_read": False,
        "holdout_read": False,
        "models_saved": False,
    }
    oof_frame = tr[["vehicle_id", "time_step", "fold", "target", "weight"]].copy()
    for c in ("C0", "C1"):
        for s in SEEDS:
            oof_frame[f"{c}_seed{s}"] = oof[c][s]
    oof_frame.to_parquet(args.out / "oof_predictions.parquet", index=False)
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2), newline="\n", encoding="utf-8"
    )
    for key, r in per_seed.items():
        with mlflow.start_run(run_name=key):
            cfg, seed = key.split("_seed")
            mlflow.log_params(
                {
                    "config": cfg,
                    "seed": int(seed),
                    "early_stopping": "auto" if cfg == "C0" else False,
                    "max_iter": 100,
                    "folds": FOLDS,
                    "fold_seed": FOLD_SEED,
                    "git_commit": git,
                    "status": "RESEARCH_ONLY",
                    "model_saved": False,
                    "c1_predictions_reused_from_seed42": bool(
                        cfg == "C1" and invariant and int(seed) != 42
                    ),
                }
            )
            mlflow.log_metrics(r)
    with mlflow.start_run(run_name="summary"):
        mlflow.log_metrics(
            {
                "delta_ap_point": primary["point"],
                "delta_ap_ci_low": primary["ci95"][0],
                "delta_ap_ci_high": primary["ci95"][1],
                "control_c1_validation_ap": control["c1_validation_ap"],
            }
        )
        mlflow.log_param("verdict", primary["verdict"])
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "c1_seed_invariant",
                    "c1_seed_invariance_fold0_max_abs_diff",
                    "seed_variability_descriptive",
                    "delta_ap_by_seed_descriptive",
                    "primary_delta_mean_over_seeds_vehicle_bootstrap",
                    "validation_control",
                    "total_seconds",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
