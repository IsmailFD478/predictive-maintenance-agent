"""Single final evaluation of the frozen C1 candidate on the reserved vehicles (V1 schema).

Reads only the saved final model (fingerprint checked) and data/processed/scania-holdout-v1
(manifest checked); computes the metrics fixed in docs/SCANIA_GEL_EVALUATION_FINALE.md and
writes one report. A start marker is created exclusively before anything is read: a second
execution is refused, even after a failure. No comparator, no recalibration, no threshold
change.

    python -m scania.final_evaluation --confirm-final-evaluation
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss, roc_auc_score

from scania import final_config as fc
from scania.construction import sha256


def bootstrap_ap(y, p, n=fc.BOOTSTRAP, seed=fc.BOOTSTRAP_SEED, ci=fc.CI) -> dict:
    """Percentile CI of AP, resampling vehicles (one row per vehicle)."""
    rng = np.random.default_rng(seed)
    values = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].any():
            values.append(average_precision_score(y[i], p[i]))
    lo, hi = np.percentile(values, ci)
    return {"ci": [float(lo), float(hi)], "ci_level": ci[1] - ci[0], "resamples": len(values)}


def final_metrics(ev: pd.DataFrame, p: np.ndarray, threshold: float = fc.THRESHOLD) -> dict:
    y = ev.target.to_numpy().astype(int)
    window = ev.window_class.to_numpy()
    alert = p >= threshold
    out = {
        "vehicles": len(y),
        "positives": int(y.sum()),
        "rate": float(y.mean()),
        "ap": float(average_precision_score(y, p)),
        "ap_bootstrap": bootstrap_ap(y, p),
        "roc_auc": float(roc_auc_score(y, p)),
        "threshold": {
            "value": threshold,
            "alert_budget_dev": fc.ALERT_BUDGET_DEV,
            "alert_share": float(alert.mean()),
            "alerts": int(alert.sum()),
            "precision": float(y[alert].mean()) if alert.any() else None,
            "recall": float(alert[y == 1].mean()),
            "recall_by_window": {
                str(k): float(alert[window == k].mean()) if (window == k).any() else None
                for k in (1, 2, 3, 4)
            },
            "positives_by_window": {str(k): int((window == k).sum()) for k in (1, 2, 3, 4)},
        },
    }
    order = np.argsort(-p, kind="stable")
    for s in fc.TOP:
        top = np.zeros(len(p), bool)
        top[order[: int(np.ceil(s * len(p)))]] = True
        out[f"top{int(s * 100)}"] = {
            "precision": float(y[top].mean()),
            "recall": float(top[y == 1].mean()),
        }
    quart = pd.qcut(ev.time_step, 4, labels=False).to_numpy()
    out["by_age_quartile"] = {
        str(q): {
            "vehicles": int((quart == q).sum()),
            "positives": int(y[quart == q].sum()),
            "ap": float(average_precision_score(y[quart == q], p[quart == q]))
            if 0 < y[quart == q].sum() < (quart == q).sum()
            else None,
        }
        for q in range(4)
    }
    dec = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False).to_numpy()
    out["reliability_descriptive"] = {
        "mean_score": float(p.mean()),
        "brier": float(brier_score_loss(y, p)),
        "brier_constant_rate": float(brier_score_loss(y, np.full(len(y), y.mean()))),
        "deciles": [
            {"mean_score": float(p[dec == d].mean()), "observed_rate": float(y[dec == d].mean())}
            for d in range(10)
        ],
    }
    return out


def load_model(model_dir: Path = fc.MODEL_DIR):
    import joblib

    meta = json.loads((model_dir / "metadata.json").read_text())
    if sha256(model_dir / "model.joblib") != meta["model_sha256"]:
        raise ValueError("Final model differs from its recorded fingerprint")
    bundle = joblib.load(model_dir / "model.joblib")
    if bundle["threshold"] != fc.THRESHOLD or bundle["candidate"] != fc.CANDIDATE:
        raise ValueError("Saved model does not match the frozen settings")
    return bundle, meta


def evaluate(confirm: bool, report: Path = fc.FINAL_REPORT, holdout: Path = fc.HOLDOUT_V1):
    if not confirm:
        raise PermissionError("Pass --confirm-final-evaluation")
    marker = report.with_suffix(".started")
    if report.exists():
        raise FileExistsError(f"{report} exists; the final evaluation runs once")
    with open(marker, "x") as f:  # exclusive: refuses any second start
        f.write("started\n")
    bundle, meta = load_model()
    manifest = json.loads((holdout / "manifest.json").read_text())
    for name, digest in manifest["outputs_sha256"].items():
        if sha256(holdout / name) != digest:
            raise ValueError(f"{name} differs from its manifest")
    ev = pd.read_parquet(holdout / "evaluation.parquet").sort_values("vehicle_id")
    feats = pd.read_parquet(holdout / "features.parquet").set_index("vehicle_id")
    X = feats.loc[ev.vehicle_id, bundle["columns"]].to_numpy(dtype=np.float64)
    p = bundle["model"].predict_proba(X)[:, 1]
    result = {
        "candidate": fc.CANDIDATE,
        "model_sha256": meta["model_sha256"],
        "holdout_manifest_sha256": sha256(holdout / "manifest.json"),
        "excluded_no_evaluable_instant": len(manifest["excluded_no_evaluable_instant"]),
        "metrics": final_metrics(ev.reset_index(drop=True), p),
        "output": "risk score, not a calibrated probability",
        "comparator": None,
        "official_validation_read": False,
        "official_test_read": False,
    }
    report.write_text(json.dumps(result, indent=2), newline="\n")
    print(json.dumps(result["metrics"]["threshold"], indent=1))
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--confirm-final-evaluation", action="store_true")
    a = parser.parse_args(argv)
    evaluate(a.confirm_final_evaluation)


if __name__ == "__main__":
    main()
