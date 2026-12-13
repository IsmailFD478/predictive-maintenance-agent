"""Feature-family ablation on SCANIA v2 data (validation only, research only).

Same fit/validation parquet, same algorithm and parameters as the retained v2 candidate
(``scania.v2.fit_pipeline``, 31 leaves), same seed and weights. Only the feature columns
change between variants. Never reads ``holdout.parquet`` nor the official test files.
No model is saved, registered or promoted.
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
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score
from threadpoolctl import threadpool_limits

from scania.v2 import DROP, fit_pipeline

LEAVES = 31  # retained v2 candidate; fixed before the ablation, not tuned here
BUDGETS = (0.05, 0.20)  # analysis conventions (share of vehicles flagged), not requirements
BOOTSTRAP = 1000
BOOTSTRAP_SEED = 20261213
FAMILIES = ("base", "level", "missing", "rate", "histogram", "specs")
SUFFIXES = {
    "loglast": "level",
    "logmean5": "level",
    "missing5": "missing",
    "lograte": "rate",
    "negative_delta": "rate",
    "fraction": "histogram",
    "fraction_change": "histogram",
    "entropy": "histogram",
    "bin_index_mean": "histogram",
}
CORE = ("base", "level", "missing")
VARIANTS: dict[str, tuple[str, ...]] = {
    "full": FAMILIES,
    **{f"without_{f}": tuple(x for x in FAMILIES if x != f) for f in FAMILIES if f != "base"},
    "core": CORE,
    "core_plus_rate": CORE + ("rate",),
    "core_plus_histogram": CORE + ("histogram",),
    "core_plus_specs": CORE + ("specs",),
}


def family(column: str) -> str:
    """Feature family of a v2 column; unknown columns are an error, never ignored."""
    if column in ("age_log", "history_log"):
        return "base"
    if column.startswith("spec__"):
        return "specs"
    suffix = column.rsplit("__", 1)[-1] if "__" in column else ""
    if suffix not in SUFFIXES:
        raise ValueError("Unassigned feature column: " + column)
    return SUFFIXES[suffix]


def variant_columns(columns: list[str]) -> dict[str, list[str]]:
    """Columns of each variant, defined from the families only (before any training)."""
    features = sorted(set(columns) - DROP)
    groups = {f: [c for c in features if family(c) == f] for f in FAMILIES}
    empty = [f for f, cols in groups.items() if not cols]
    if empty:
        raise ValueError("Empty feature families: " + ", ".join(empty))
    return {name: sorted(c for f in fams for c in groups[f]) for name, fams in VARIANTS.items()}


def at_budget(y: np.ndarray, p: np.ndarray, share: float) -> dict:
    """Flag exactly the top ``ceil(share*n)`` scores (stable order) and count errors."""
    y = np.asarray(y, dtype=int)
    k = int(np.ceil(share * len(y)))
    flagged = np.zeros(len(y), dtype=bool)
    flagged[np.argsort(-np.asarray(p), kind="stable")[:k]] = True
    tp = int((flagged & (y == 1)).sum())
    fp = int((flagged & (y == 0)).sum())
    fn = int((~flagged & (y == 1)).sum())
    return {
        "alerts": k,
        "precision": tp / k if k else 0.0,
        "recall": tp / (tp + fn) if tp + fn else 0.0,
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def paired_bootstrap(
    y: np.ndarray,
    predictions: dict[str, np.ndarray],
    reference: str = "full",
    n: int = BOOTSTRAP,
    seed: int = BOOTSTRAP_SEED,
) -> dict:
    """Resample validation vehicles (one row each); same resamples for every variant."""
    y = np.asarray(y, dtype=int)
    rng = np.random.default_rng(seed)
    ap = {name: [] for name in predictions}
    for _ in range(n):
        idx = rng.integers(0, len(y), len(y))
        if y[idx].min() == y[idx].max():
            continue
        for name, p in predictions.items():
            ap[name].append(average_precision_score(y[idx], p[idx]))
    out = {}
    ref = np.array(ap[reference])
    for name, values in ap.items():
        v = np.array(values)
        d = v - ref
        out[name] = {
            "ap_ci95": [float(np.percentile(v, 2.5)), float(np.percentile(v, 97.5))],
            "delta_vs_" + reference: float(d.mean()),
            "delta_ci95": [float(np.percentile(d, 2.5)), float(np.percentile(d, 97.5))],
            "share_resamples_better": float((d > 0).mean()),
            "resamples": len(v),
        }
    return out


def sha256(path: Path) -> str:
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def git_commit() -> str:
    try:
        return subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "unknown"


def run(data: Path, out: Path, uri: str, bootstrap: int = BOOTSTRAP) -> dict:
    """Fit every variant on fit.parquet, score validation.parquet, log to MLflow."""
    import mlflow

    if out.exists() and any(out.iterdir()):
        raise FileExistsError(f"{out} is not empty: previous results are never overwritten")
    fit_path, val_path = data / "fit.parquet", data / "validation.parquet"
    fit = pd.read_parquet(fit_path)
    val = pd.read_parquet(val_path)
    if fit.target.nunique() != 2 or val.target.nunique() != 2:
        raise ValueError("Both classes required")
    if set(fit.vehicle_id) & set(val.vehicle_id):
        raise ValueError("Fit and validation vehicles overlap")
    columns = variant_columns(list(fit.columns))
    missing = sorted(set(columns["full"]) - set(val.columns))
    if missing:
        raise ValueError("Validation lacks features: " + ", ".join(missing[:5]))
    out.mkdir(parents=True, exist_ok=True)
    protocol = {
        "purpose": "feature-family ablation, research only, no promotion",
        "data": {"fit": fit_path.as_posix(), "validation": val_path.as_posix()},
        "sha256": {"fit": sha256(fit_path), "validation": sha256(val_path)},
        "holdout_read": False,
        "official_test_read": False,
        "algorithm": "scania.v2.fit_pipeline (HistGradientBoosting, 180 iter, no early stop)",
        "max_leaf_nodes": LEAVES,
        "random_state": 42,
        "sample_weight": "fit.parquet weight column (each vehicle sums to 1)",
        "threads": 2,
        "families": {name: list(fams) for name, fams in VARIANTS.items()},
        "n_features": {name: len(cols) for name, cols in columns.items()},
        "budgets_share_of_vehicles": list(BUDGETS),
        "budgets_note": "analysis conventions, not professor requirements",
        "bootstrap": {"resamples": bootstrap, "seed": BOOTSTRAP_SEED, "unit": "vehicle"},
        "git_commit": git_commit(),
    }
    # Written before any model is fitted.
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2), newline="\n")
    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("scania-risk48-v2-ablation")
    y = val.target.to_numpy(dtype=int)
    predictions, results = {}, []
    for name, cols in columns.items():
        print("variant", name, len(cols), "features", flush=True)
        with threadpool_limits(limits=2), mlflow.start_run(run_name=name) as active:
            model = fit_pipeline(fit, cols, LEAVES)
            p = model.predict_proba(val[cols])[:, 1]
            del model
            predictions[name] = p
            row = {
                "variant": name,
                "families": list(VARIANTS[name]),
                "n_features": len(cols),
                "run_id": active.info.run_id,
                "average_precision": float(average_precision_score(y, p)),
                "roc_auc": float(roc_auc_score(y, p)),
            }
            for share in BUDGETS:
                for key, value in at_budget(y, p, share).items():
                    row[f"top{round(share * 100)}_{key}"] = value
            mlflow.log_params(
                {
                    "variant": name,
                    "families": ",".join(VARIANTS[name]),
                    "n_features": len(cols),
                    "max_leaf_nodes": LEAVES,
                    "fit_sha256": protocol["sha256"]["fit"],
                    "validation_sha256": protocol["sha256"]["validation"],
                    "scope": "RESEARCH_ONLY_ABLATION",
                }
            )
            mlflow.log_metrics(
                {"validation_" + k: v for k, v in row.items() if isinstance(v, int | float)}
            )
            results.append(row)
    pd.DataFrame({"vehicle_id": val.vehicle_id.to_numpy(), "target": y, **predictions}).to_parquet(
        out / "validation_predictions.parquet", index=False
    )
    intervals = paired_bootstrap(y, predictions, n=bootstrap)
    for row in results:
        row.update(intervals[row["variant"]])
    (out / "results.json").write_text(json.dumps(results, indent=2), newline="\n")
    table = pd.DataFrame(results).drop(columns=["families"])
    table.to_csv(out / "results.csv", index=False, lineterminator="\n")
    with mlflow.start_run(run_name="summary"):
        mlflow.log_param("scope", "RESEARCH_ONLY_ABLATION")
        mlflow.log_artifact(str(out / "protocol.json"))
        mlflow.log_artifact(str(out / "results.json"))
    return {"protocol": protocol, "results": results}


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", type=Path, default=Path("data/processed/scania-v2"))
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-ablation"))
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    parser.add_argument("--bootstrap", type=int, default=BOOTSTRAP)
    args = parser.parse_args()
    summary = run(args.data, args.out, args.uri, args.bootstrap)
    cols = ["variant", "n_features", "average_precision", "ap_ci95", "delta_vs_full"]
    print(pd.DataFrame(summary["results"])[cols].to_string(index=False))
