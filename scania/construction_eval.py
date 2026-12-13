"""L0 vs L1 training-instant selection: 20 out-of-fold fits of C1 on a frozen evaluation set.

Protocol: docs/SCANIA_PROTOCOLE_CONSTRUCTION.md (sections 1-4, fixed before execution; the
preparation and checks are in section 8). Reads only data/processed/scania-construction/
(after checking its SHA-256 manifest), writes only into a new artifacts folder, logs runs in a
separate MLflow experiment, saves and registers no model. Never reads the official
validation, the official test or the v2 holdout.
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"
import argparse
import json
import subprocess
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import psutil
from scipy.stats import spearmanr
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from scania.construction import L1_SEEDS, RULES, sha256
from scania.early_stopping import REFERENCE, model

PREP = Path("data/processed/scania-construction")
BOOTSTRAP = 1000
BOOTSTRAP_SEED = 20261219
MODEL_SEED = 42  # C1 is seed-invariant (verified in the early-stopping experiment)
TOP = (0.01, 0.05, 0.10, 0.20)
MEMORY_LIMIT_MB = 6000
EXPERIMENT = "scania-risk48-construction"


def top_k(y, p, share):
    k = int(np.ceil(share * len(y)))
    idx = np.argsort(-p, kind="stable")[:k]
    hits = int(y[idx].sum())
    return {"precision": hits / k, "recall": hits / max(int(y.sum()), 1), "k": k}


def metrics(ev: pd.DataFrame, p: np.ndarray) -> dict:
    y = ev.target.to_numpy()
    out = {
        "ap": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "spearman_score_age": float(spearmanr(p, ev.time_step).statistic),
    }
    for s in TOP:
        out[f"top{int(s * 100)}"] = top_k(y, p, s)
    neg = y == 0
    for k in (1, 2, 3, 4):
        pos = (y == 1) & (ev.window_class.to_numpy() == k)
        sel = neg | pos
        out[f"roc_auc_window{k}"] = float(roc_auc_score(y[sel], p[sel])) if pos.any() else None
        out[f"positives_window{k}"] = int(pos.sum())
    return out


def bootstrap_delta(y, base, variants: dict, n=BOOTSTRAP, seed=BOOTSTRAP_SEED):
    """CI of mean_s[AP(L1,s) - AP(L0)], one row per vehicle, same draw for every seed."""
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0:
            continue
        b = average_precision_score(y[i], base[i])
        d.append(np.mean([average_precision_score(y[i], v[i]) - b for v in variants.values()]))
    lo, hi = np.percentile(d, [2.5, 97.5])
    point = float(
        np.mean(
            [
                average_precision_score(y, v) - average_precision_score(y, base)
                for v in variants.values()
            ]
        )
    )
    verdict = "L1_better" if lo > 0 else "L1_worse" if hi < 0 else "inconclusive"
    return {"point": point, "ci95": [float(lo), float(hi)], "resamples": len(d), "verdict": verdict}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prep", type=Path, default=PREP)
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-construction"))
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    manifest = json.loads((args.prep / "manifest.json").read_text(encoding="utf-8"))
    for name, digest in manifest["outputs_sha256"].items():
        if sha256(args.prep / name) != digest:
            raise ValueError(f"{name} differs from the frozen preparation")
    import mlflow

    cols = list(joblib.load(REFERENCE)["columns"])
    feats = pd.read_parquet(args.prep / "features.parquet")
    if sorted(feats.columns[3:]) != cols:
        raise ValueError("Feature columns differ from the v1 schema")
    inst = pd.read_parquet(args.prep / "instants.parquet")
    ev = pd.read_parquet(args.prep / "evaluation.parquet").sort_values("vehicle_id")
    ev = ev.reset_index(drop=True).merge(feats, on=["vehicle_id", "pos", "time_step"], how="left")
    y = ev.target.to_numpy()
    preds, fits, t0 = {}, [], time.perf_counter()
    args.out.mkdir(parents=True, exist_ok=True)
    with threadpool_limits(2):
        for rule in RULES:
            rows = inst[(inst.rule == rule) & inst.included]
            train = rows[["vehicle_id", "pos", "target", "weight", "fold"]].merge(
                feats, on=["vehicle_id", "pos"], how="left", validate="one_to_one"
            )
            p = np.full(len(ev), np.nan)
            for f in range(5):
                learn = train[train.fold != f]
                held = (ev.fold == f).to_numpy()
                if set(learn.vehicle_id) & set(ev.vehicle_id[held]):
                    raise ValueError("Evaluated vehicle in its own training set")
                start = time.perf_counter()
                m = model("C1", MODEL_SEED)
                m.fit(
                    learn[cols],
                    learn.target.astype(int),
                    histgradientboostingclassifier__sample_weight=learn.weight.to_numpy(),
                )
                p[held] = m.predict_proba(ev.loc[held, cols])[:, 1]
                mem = psutil.Process().memory_info().rss / 2**20
                fits.append(
                    {
                        "rule": rule,
                        "fold": f,
                        "train_examples": len(learn),
                        "train_vehicles": int(learn.vehicle_id.nunique()),
                        "n_iter": int(m.steps[-1][1].n_iter_),
                        "seconds": round(time.perf_counter() - start, 1),
                        "rss_mb": round(mem),
                    }
                )
                print(fits[-1], flush=True)
                if mem > MEMORY_LIMIT_MB:
                    raise MemoryError(f"Memory {mem:.0f} MB above the protocol limit")
            preds[rule] = p
    per_rule = {r: metrics(ev, p) for r, p in preds.items()}
    l1 = {r: preds[r] for r in RULES[1:]}
    primary = bootstrap_delta(y, preds["L0"], l1)
    ap_l1 = [per_rule[r]["ap"] for r in RULES[1:]]
    summary = {
        "protocol": "docs/SCANIA_PROTOCOLE_CONSTRUCTION.md",
        "git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
        "evaluation_sha256": manifest["outputs_sha256"]["evaluation.parquet"],
        "evaluation": {"vehicles": len(ev), "positives": int(y.sum()), "rate": float(y.mean())},
        "per_rule": per_rule,
        "delta_ap_by_seed_descriptive": {
            r: per_rule[r]["ap"] - per_rule["L0"]["ap"] for r in RULES[1:]
        },
        "l1_seed_variability_descriptive": {
            "min": min(ap_l1),
            "max": max(ap_l1),
            "mean": float(np.mean(ap_l1)),
            "sd": float(np.std(ap_l1, ddof=1)),
        },
        "primary_delta_mean_over_l1_seeds_vehicle_bootstrap": primary,
        "fits": fits,
        "total_seconds": round(time.perf_counter() - t0, 1),
        "official_validation_read": False,
        "official_test_read": False,
        "holdout_read": False,
        "models_saved": False,
    }
    out = ev[["vehicle_id", "fold", "time_step", "target", "window_class"]].copy()
    for r, p in preds.items():
        out[r] = p
    out.to_parquet(args.out / "oof_predictions.parquet", index=False)
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2), newline="\n", encoding="utf-8"
    )
    mlflow.set_tracking_uri(args.uri)
    mlflow.set_experiment(EXPERIMENT)
    for r in RULES:
        with mlflow.start_run(run_name=r):
            mlflow.log_params(
                {
                    "rule": r,
                    "model": "C1 (early_stopping=False, 100 iterations)",
                    "l1_seeds": str(L1_SEEDS),
                    "git_commit": summary["git_commit"],
                    "evaluation_sha256": summary["evaluation_sha256"],
                    "status": "RESEARCH_ONLY",
                    "model_saved": False,
                }
            )
            mlflow.log_metrics({k: v for k, v in per_rule[r].items() if isinstance(v, float)})
    with mlflow.start_run(run_name="summary"):
        mlflow.log_metrics(
            {
                "delta_ap_point": primary["point"],
                "delta_ap_ci_low": primary["ci95"][0],
                "delta_ap_ci_high": primary["ci95"][1],
            }
        )
        mlflow.log_param("verdict", primary["verdict"])
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "per_rule",
                    "delta_ap_by_seed_descriptive",
                    "l1_seed_variability_descriptive",
                    "primary_delta_mean_over_l1_seeds_vehicle_bootstrap",
                    "total_seconds",
                )
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
