"""Single, prespecified development fit. Run from repository root."""

import hashlib
import json
from pathlib import Path

import joblib
import mlflow
import numpy as np
import pandas as pd
from sklearn.impute import SimpleImputer
from sklearn.model_selection import train_test_split
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sksurv.linear_model import CoxPHSurvivalAnalysis
from sksurv.metrics import brier_score, concordance_index_ipcw
from sksurv.nonparametric import CensoringDistributionEstimator, SurvivalFunctionEstimator
from sksurv.util import Surv

RAW = Path("data/raw/scania")
FOLDS = Path("data/processed/scania-dev-consolidated/folds.csv")
PIN = "3f4f37beef6a8342ca8c27c7c4b885167abf3ca6d20f24ba3e5f1ce00a24f9d4"
OUT = Path("artifacts/scania-rul")
PROTOCOL = Path("docs/SCANIA_RUL.md")


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def allowed(path, ids):
    with path.open("rb") as stream:
        next(stream)
        for line in stream:
            key, _, payload = line.partition(b",")
            if key in ids:
                yield key, payload


def target(t, end, event):
    if event not in (0, 1) or not np.isfinite([t, end]).all() or t < 0:
        raise ValueError("Invalid follow-up")
    return (bool(event), end - t) if end > t else None


def population():
    folds = FOLDS.read_bytes()
    if hashlib.sha256(folds).hexdigest() != PIN:
        raise ValueError("Unverified development population")
    ids = {r.split(b",")[0] for r in folds.splitlines()[1:]}
    labels = dict(allowed(RAW / "train_tte.csv", ids))
    if len(ids) != 19840 or labels.keys() != ids:
        raise ValueError("Unexpected population")
    source = RAW / "train_operational_readouts.csv"
    with source.open() as stream:
        sensors = stream.readline().strip().split(",")[2:]
    if len(set(sensors)) != 105:
        raise ValueError("Unexpected schema")
    previous = {}
    second = {}
    for key, payload in allowed(source, ids):
        t = float(payload.split(b",", 1)[0])
        if not np.isfinite(t) or t <= previous.get(key, -1):
            raise ValueError("Invalid chronology")
        if key in previous and key not in second:
            second[key] = payload
        previous[key] = t
    rows = []
    outcomes = []
    kept = []
    for key in sorted(second, key=int):
        values = second[key].strip().split(b",")
        end, event = labels[key].strip().split(b",")
        y = target(float(values[0]), float(end), int(event))
        if y is not None:
            rows.append([float(v) if v not in (b"", b"NA") else np.nan for v in values])
            outcomes.append(y)
            kept.append(int(key))
    x = pd.DataFrame(rows, index=kept, columns=["age", *[s + "__last" for s in sensors]])
    y = Surv.from_arrays(*zip(*outcomes, strict=True))
    return x, y, {"short": len(ids) - len(second), "nonpositive": len(second) - len(x)}


def evaluate(model, x, train, val):
    censor = CensoringDistributionEstimator().fit(train)
    times = [
        t
        for t in (48, 96, 192, 384)
        if t < train["time"].max()
        and np.mean(train["time"] >= t) >= 0.1
        and censor.predict_proba([t])[0] > 0.1
    ]
    tau = max(times)
    test = val.copy()
    test[test["time"] > tau] = (False, np.nextafter(float(tau), np.inf))
    km = SurvivalFunctionEstimator().fit(train).predict_proba(times)
    predictions = np.array([fn(times) for fn in model.predict_survival_function(x)])
    metrics = {}
    for name, risk, survival in (
        ("km", np.zeros(len(test)), np.tile(km, (len(test), 1))),
        ("cox", model.predict(x), predictions),
    ):
        metrics[name + "_uno"] = float(concordance_index_ipcw(train, test, risk, tau=tau)[0])
        scores = brier_score(train, test, survival, times)[1]
        metrics[name + "_mean_brier"] = float(scores.mean())
        for t, b in zip(times, scores, strict=True):
            metrics[f"{name}_brier_{t}"] = float(b)
    return times, metrics, km.tolist()


def main():
    if OUT.exists():
        raise FileExistsError(OUT)
    if not mlflow.get_tracking_uri().startswith(("http://127.0.0.1:", "http://localhost:")):
        raise ValueError("Use local MLflow")
    mlflow.set_experiment("scania-rul-development")
    x, y, excluded = population()
    tr, va = train_test_split(np.arange(len(x)), test_size=0.2, random_state=42)
    OUT.mkdir(parents=True)
    model = make_pipeline(
        SimpleImputer(strategy="median"), StandardScaler(), CoxPHSurvivalAnalysis(alpha=100.0)
    )
    model.fit(x.iloc[tr], y[tr])
    path = OUT / "model.joblib"
    joblib.dump(model, path)
    print("Saved", digest(path), flush=True)
    times, metrics, km = evaluate(model, x.iloc[va], y[tr], y[va])
    with mlflow.start_run(run_name="cox-second-readout") as run:
        meta = {
            "status": "RESEARCH_ONLY",
            "run_id": run.info.run_id,
            "model_sha256": digest(path),
            "folds_sha256": PIN,
            "protocol_sha256": digest(PROTOCOL),
            "lock_sha256": digest(Path("uv.lock")),
            "excluded": excluded,
            "horizons": times,
            "km": km,
            "metrics": metrics,
            "columns": list(x.columns),
        }
        for name, idx in (("train", tr), ("validation", va)):
            meta[name] = {
                "n": len(idx),
                "events": int(y[idx]["event"].sum()),
                "ids_sha256": hashlib.sha256(
                    x.index[idx].to_numpy(dtype="<i8").tobytes()
                ).hexdigest(),
            }
        (OUT / "metadata.json").write_text(
            json.dumps(meta, indent=2, allow_nan=False), encoding="utf8"
        )
        mlflow.log_params(
            {"alpha": 100, "seed": 42, "landmark": 2, "model_sha256": meta["model_sha256"]}
        )
        mlflow.log_metrics(metrics)
        mlflow.log_artifact(str(PROTOCOL))
        mlflow.log_artifacts(str(OUT), "rul")
        print({k: v for k, v in meta.items() if k != "columns"})


if __name__ == "__main__":
    main()
