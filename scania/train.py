"""Compare baselines on validation only; log every run, pin the selected model version."""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.dummy import DummyClassifier
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

DROP = ["vehicle_id", "time_step", "target", "weight"]


def metrics(y, p, threshold):
    pred = p >= threshold
    tn, fp, fn, tp = confusion_matrix(y, pred, labels=[0, 1]).ravel()
    return {
        "average_precision": float(average_precision_score(y, p)),
        "precision": float(precision_score(y, pred, zero_division=0)),
        "recall": float(recall_score(y, pred, zero_division=0)),
        "f1": float(f1_score(y, pred, zero_division=0)),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
        "cost_per_vehicle": float((fp + 10 * fn) / len(y)),
    }


def fit(data: Path, out: Path, uri: str):
    import mlflow
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("scania-risk48")
    tr = pd.read_parquet(data / "train.parquet")
    va = pd.read_parquet(data / "validation.parquet")
    cols = sorted(set(tr.columns) - set(DROP))
    if tr.target.nunique() != 2 or va.target.nunique() != 2:
        raise ValueError("Both classes required")
    candidates = {
        "majority": make_pipeline(
            SimpleImputer(keep_empty_features=True), DummyClassifier(strategy="prior")
        ),
        "logistic": make_pipeline(
            SimpleImputer(keep_empty_features=True),
            StandardScaler(),
            LogisticRegression(max_iter=1000, class_weight="balanced", random_state=42),
        ),
        "gradient": make_pipeline(
            SimpleImputer(keep_empty_features=True),
            HistGradientBoostingClassifier(
                max_iter=100,
                max_leaf_nodes=15,
                l2_regularization=1,
                random_state=42,
                class_weight="balanced",
            ),
        ),
    }
    with (data / "train.parquet").open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    out.mkdir(parents=True, exist_ok=True)
    source_sha = hashlib.sha256(
        b"".join(p.read_bytes() for p in sorted(Path("scania").glob("*.py")))
    ).hexdigest()
    scores = []
    for name, model in candidates.items():
        with mlflow.start_run(run_name=name) as run:
            model.fit(
                tr[cols],
                tr.target,
                **{model.steps[-1][0] + "__sample_weight": tr.weight.to_numpy()},
            )
            prob = model.predict_proba(va[cols])[:, 1]
            threshold = min(
                np.linspace(0.01, 0.99, 99),
                key=lambda t: metrics(va.target, prob, t)["cost_per_vehicle"],
            )
            m = metrics(va.target, prob, threshold)
            bundle = {
                "model": model,
                "columns": cols,
                "threshold": float(threshold),
                "task": "repair_within_48_anonymized_steps",
                "status": "RESEARCH_ONLY",
                "feature_schema": 1,
                "training_sha256": digest,
            }
            path = out / f"{name}.joblib"
            joblib.dump(bundle, path)
            mlflow.log_params(
                {
                    "algorithm": name,
                    "horizon": 48,
                    "seed": 42,
                    "threshold": threshold,
                    "cost_fp": 1,
                    "cost_fn": 10,
                    "landmarks_max": 8,
                    "train_sha256": digest,
                    "source_sha256": source_sha,
                    "status": "RESEARCH_ONLY",
                }
            )
            mlflow.log_metrics({"validation_" + k: v for k, v in m.items()})
            mlflow.log_artifact(str(path), artifact_path="model")
            scores.append(
                {
                    "algorithm": name,
                    "run_id": run.info.run_id,
                    "artifact": path.name,
                    "threshold": float(threshold),
                    **m,
                }
            )
    best = min(
        [s for s in scores if s["algorithm"] != "majority"], key=lambda s: s["cost_per_vehicle"]
    )
    client = MlflowClient()
    name = "scania-risk48"
    try:
        client.get_registered_model(name)
    except mlflow.exceptions.MlflowException:
        client.create_registered_model(name)
    ver = client.create_model_version(
        name=name, source=f"runs:/{best['run_id']}/model", run_id=best["run_id"]
    )
    selection = {
        "name": name,
        "version": str(ver.version),
        "run_id": best["run_id"],
        "artifact_path": "model/" + best["artifact"],
        "tracking_uri": uri,
        "selection": "validation cost FP=1 FN=10 (project assumption, not SCANIA official costs)",
        "status": "RESEARCH_ONLY",
        "beats_majority": best["cost_per_vehicle"] < scores[0]["cost_per_vehicle"],
    }
    (out / "selection.json").write_text(json.dumps(selection, indent=2), newline="\n")
    (out / "validation.json").write_text(json.dumps(scores, indent=2), newline="\n")
    return selection


def load_version(selection):
    import mlflow
    from mlflow import MlflowClient

    mlflow.set_tracking_uri(selection["tracking_uri"])
    v = MlflowClient().get_model_version(selection["name"], str(selection["version"]))
    if v.run_id != selection["run_id"]:
        raise ValueError("Registry run mismatch")
    path = mlflow.artifacts.download_artifacts(
        run_id=v.run_id, artifact_path=selection["artifact_path"]
    )
    return joblib.load(path)


def evaluate(data, out, selection):
    s = json.loads(selection.read_text())
    b = load_version(s)
    te = pd.read_parquet(data / "test.parquet")
    result = metrics(te.target, b["model"].predict_proba(te[b["columns"]])[:, 1], b["threshold"])
    import mlflow

    with mlflow.start_run(run_id=s["run_id"]):
        mlflow.log_metrics({"test_" + k: v for k, v in result.items()})
    Path("reports").mkdir(exist_ok=True)
    Path("reports/scania-test.json").write_text(json.dumps(result, indent=2), newline="\n")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    import argparse

    p = argparse.ArgumentParser()
    p.add_argument("--data", type=Path, default=Path("data/processed/scania"))
    p.add_argument("--out", type=Path, default=Path("artifacts/scania"))
    p.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    p.add_argument("--evaluate", action="store_true")
    a = p.parse_args()
    if a.evaluate:
        evaluate(a.data, a.out, a.out / "selection.json")
    else:
        print(json.dumps(fit(a.data, a.out, a.uri), indent=2))
