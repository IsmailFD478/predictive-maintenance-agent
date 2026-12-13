"""V1 with vs without the explicit time columns (age, history_count), validation only.

Protocol fixed beforehand in docs/SCANIA_DIAGNOSTIC.md (section 6). Same V1 examples,
weights and parameters as scania/train.py ("gradient" candidate); only two columns are
removed in variant B. Variant A is refitted and must reproduce the registered V1 model's
validation predictions within 1e-9. Never reads the official test nor the V2 holdout.
No model is saved, registered or promoted; V1/V2 selections are not touched.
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
from scipy.stats import spearmanr
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from threadpoolctl import threadpool_limits

from scania.diagnose import RAW, V1, ranking, read_csv, read_parquet
from scania.train import DROP

TIME_COLUMNS = ("age", "history_count")
REFERENCE = Path("artifacts/scania/gradient.joblib")
REFERENCE_SHA256 = "c78adf5a9dbe49cc8f2a7c882c4d8a9418b1bd80933500393319f9d8a3bd2d8a"
TOLERANCE = 1e-9
PRIMARY_SEED = 42
SENSITIVITY_SEEDS = (1, 2, 3, 4)
BOOTSTRAP = 1000
BOOTSTRAP_SEED = 20261215
EXPERIMENT = "scania-risk48-age-ablation"


def gradient(seed: int):
    """Exactly the 'gradient' candidate of scania/train.py; only random_state varies."""
    return make_pipeline(
        SimpleImputer(keep_empty_features=True),
        HistGradientBoostingClassifier(
            max_iter=100,
            max_leaf_nodes=15,
            l2_regularization=1,
            random_state=seed,
            class_weight="balanced",
        ),
    )


def columns(reference: list[str], variant: str) -> list[str]:
    if variant == "A":
        return list(reference)
    if variant == "B":
        out = [c for c in reference if c not in TIME_COLUMNS]
        if len(out) != len(reference) - len(TIME_COLUMNS):
            raise ValueError("Time columns missing from the reference schema")
        return out
    raise ValueError(variant)


def paired_delta(y, a, b, n=BOOTSTRAP, seed=BOOTSTRAP_SEED):
    """Bootstrap over vehicles (one row each) of AP(B) - AP(A)."""
    rng = np.random.default_rng(seed)
    y, a, b = map(np.asarray, (y, a, b))
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0:
            continue
        d.append(average_precision_score(y[i], b[i]) - average_precision_score(y[i], a[i]))
    lo, hi = np.percentile(d, [2.5, 97.5])
    point = average_precision_score(y, b) - average_precision_score(y, a)
    verdict = "B_better" if lo > 0 else "B_worse" if hi < 0 else "inconclusive"
    return {
        "point": float(point),
        "ci95": [float(lo), float(hi)],
        "resamples": len(d),
        "verdict": verdict,
    }


def evaluate(y, p, classes, age):
    r = ranking(y, p)
    r["roc_auc_by_class_vs_class0"] = {
        str(k): float(
            roc_auc_score(
                np.r_[np.zeros((classes == 0).sum()), np.ones((classes == k).sum())],
                np.r_[p[classes == 0], p[classes == k]],
            )
        )
        for k in (1, 2, 3, 4)
    }
    r["spearman_score_age"] = float(spearmanr(p, age).statistic)
    return r


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-age-ablation"))
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    digest = hashlib.sha256(REFERENCE.read_bytes()).hexdigest()
    if digest != REFERENCE_SHA256:
        raise ValueError("Reference V1 model differs from the registered artifact")
    import mlflow

    ref = joblib.load(REFERENCE)
    tr = read_parquet(V1 / "train.parquet")
    va = read_parquet(V1 / "validation.parquet")
    expected = sorted(set(tr.columns) - set(DROP))
    if expected != list(ref["columns"]):
        raise ValueError("Training columns differ from the registered V1 schema")
    labels = read_csv(RAW / "validation_labels.csv").set_index("vehicle_id").class_label
    classes = labels.reindex(va.vehicle_id).to_numpy()
    if np.isnan(classes.astype(float)).any() or not np.array_equal(
        (classes > 0).astype(int), va.target.to_numpy()
    ):
        raise ValueError("Validation labels do not match the processed targets")
    y = va.target.to_numpy()
    age = va.age.to_numpy()
    reference_pred = ref["model"].predict_proba(va[ref["columns"]])[:, 1]
    args.out.mkdir(parents=True, exist_ok=True)
    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True
    ).stdout.strip()
    mlflow.set_tracking_uri(args.uri)
    mlflow.set_experiment(EXPERIMENT)
    results, preds = {}, {}
    with threadpool_limits(2):
        for seed in (PRIMARY_SEED, *SENSITIVITY_SEEDS):
            for variant in ("A", "B"):
                cols = columns(ref["columns"], variant)
                start = time.perf_counter()
                model = gradient(seed)
                model.fit(
                    tr[cols],
                    tr.target,
                    histgradientboostingclassifier__sample_weight=tr.weight.to_numpy(),
                )
                p = model.predict_proba(va[cols])[:, 1]
                est = model.steps[-1][1]
                r = evaluate(y, p, classes, age)
                r["in_sample_ap_weighted"] = float(
                    average_precision_score(
                        tr.target, model.predict_proba(tr[cols])[:, 1], sample_weight=tr.weight
                    )
                )
                r["n_iter"] = int(est.n_iter_)
                r["early_stopping_active"] = bool(est.do_early_stopping_)
                r["n_columns"] = len(cols)
                r["seconds"] = round(time.perf_counter() - start, 1)
                key = f"{variant}_seed{seed}"
                results[key] = r
                preds[key] = p
                with mlflow.start_run(run_name=key):
                    mlflow.log_params(
                        {
                            "variant": variant,
                            "seed": seed,
                            "removed_columns": "" if variant == "A" else ",".join(TIME_COLUMNS),
                            "n_columns": len(cols),
                            "max_iter": 100,
                            "max_leaf_nodes": 15,
                            "l2_regularization": 1,
                            "class_weight": "balanced",
                            "examples": "data/processed/scania/train.parquet",
                            "git_commit": git,
                            "status": "RESEARCH_ONLY",
                            "model_saved": False,
                        }
                    )
                    mlflow.log_metrics(
                        {
                            "validation_average_precision": r["average_precision"],
                            "validation_roc_auc": r["roc_auc"],
                            "validation_spearman_score_age": r["spearman_score_age"],
                            "in_sample_ap_weighted": r["in_sample_ap_weighted"],
                        }
                    )
                print(
                    key, json.dumps({k: r[k] for k in ("average_precision", "roc_auc", "seconds")})
                )
    diff = np.abs(preds[f"A_seed{PRIMARY_SEED}"] - reference_pred)
    reproduction = {
        "max_abs_diff": float(diff.max()),
        "tolerance": TOLERANCE,
        "reproduced": bool(diff.max() <= TOLERANCE),
    }
    primary = paired_delta(y, preds[f"A_seed{PRIMARY_SEED}"], preds[f"B_seed{PRIMARY_SEED}"])
    sensitivity = {
        str(s): float(
            results[f"B_seed{s}"]["average_precision"] - results[f"A_seed{s}"]["average_precision"]
        )
        for s in SENSITIVITY_SEEDS
    }
    summary = {
        "protocol": "docs/SCANIA_DIAGNOSTIC.md section 6 (rule corrected before execution)",
        "git_commit": git,
        "reference_sha256": digest,
        "validation": {"vehicles": len(y), "positives": int(y.sum())},
        "reproduction_of_registered_A": reproduction,
        "primary_seed": PRIMARY_SEED,
        "delta_ap_B_minus_A": primary,
        "sensitivity_delta_ap_point_by_seed": sensitivity,
        "runs": results,
        "official_test_read": False,
        "holdout_read": False,
        "models_saved": False,
    }
    with mlflow.start_run(run_name="summary"):
        mlflow.log_metrics(
            {
                "delta_ap_point": primary["point"],
                "delta_ap_ci_low": primary["ci95"][0],
                "delta_ap_ci_high": primary["ci95"][1],
                "reproduction_max_abs_diff": reproduction["max_abs_diff"],
            }
        )
        mlflow.log_param("verdict", primary["verdict"])
    (args.out / "summary.json").write_text(
        json.dumps(summary, indent=2), newline="\n", encoding="utf-8"
    )
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "reproduction_of_registered_A",
                    "delta_ap_B_minus_A",
                    "sensitivity_delta_ap_point_by_seed",
                )
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
