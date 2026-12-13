"""Separate SCANIA v2 experiment. Preserves v1; never reads official test files."""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["LANGSMITH_TRACING"] = "false"
os.environ.setdefault("OMP_NUM_THREADS", "2")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "2")
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    precision_recall_curve,
)
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import OneHotEncoder

SEED = 42
DROP = {"vehicle_id", "time_step", "target", "weight"}


def label(t: float, end: float, event: int):
    if event not in (0, 1) or not np.isfinite([t, end]).all() or end < t or t < 0:
        raise ValueError("Invalid observation/event time")
    if event:
        return int(end - t <= 48)
    return 0 if end - t >= 48 else None


def extract(history: pd.DataFrame, specifications: dict | None = None) -> dict:
    """Past-only log levels/rates, histogram fractions and distribution changes."""
    h = history.sort_values("time_step", kind="stable")
    if h.empty or h.time_step.duplicated().any():
        raise ValueError("Empty or duplicated history")
    times = h.time_step.to_numpy(dtype=float)
    if not np.isfinite(times).all() or (times < 0).any():
        raise ValueError("Invalid time")
    cols = sorted(
        set(h.columns)
        - DROP
        - {"class_label", "length_of_study_time_step", "in_study_repair"}
    )
    a = h[cols].tail(5).to_numpy(dtype=float, copy=True)
    a[~np.isfinite(a)] = np.nan
    last = a[-1]
    dt = times[-1] - times[max(0, len(h) - 5)]
    delta = last - a[0]
    count = np.isfinite(a).sum(axis=0)
    mean = np.divide(
        np.nansum(a, axis=0), count, out=np.full(len(cols), np.nan), where=count > 0
    )
    out = {
        "age_log": float(np.log1p(times[-1])),
        "history_log": float(np.log1p(len(h))),
    }
    groups = {}
    for j, col in enumerate(cols):

        def positive_log(x):
            return float(np.log1p(x)) if np.isfinite(x) and x >= 0 else np.nan

        out[col + "__loglast"] = positive_log(last[j])
        out[col + "__logmean5"] = positive_log(mean[j])
        out[col + "__missing5"] = float(1 - count[j] / len(a))
        out[col + "__negative_delta"] = float(np.isfinite(delta[j]) and delta[j] < 0)
        # Negative increments indicate a reset candidate, not a negative usage rate.
        out[col + "__lograte"] = (
            positive_log(delta[j] / dt) if dt > 0 and delta[j] >= 0 else np.nan
        )
        groups.setdefault(col.rsplit("_", 1)[0], []).append(j)
    for group, indices in groups.items():
        if len(indices) < 2:
            continue
        indices = sorted(indices, key=lambda j: int(cols[j].rsplit("_", 1)[1]))
        values = last[indices]
        mass = np.sum(values)
        good = np.isfinite(values).all() and (values >= 0).all() and mass > 0
        fractions = values / mass if good else np.full(len(indices), np.nan)
        old = a[0, indices]
        oldmass = np.sum(old)
        oldgood = np.isfinite(old).all() and (old >= 0).all() and oldmass > 0
        oldfractions = old / oldmass if oldgood else np.full(len(indices), np.nan)
        for k, j in enumerate(indices):
            out[cols[j] + "__fraction"] = float(fractions[k])
            out[cols[j] + "__fraction_change"] = float(fractions[k] - oldfractions[k])
        out[group + "__entropy"] = (
            float(-np.sum(fractions[fractions > 0] * np.log(fractions[fractions > 0])))
            if good
            else np.nan
        )
        out[group + "__bin_index_mean"] = (
            float(fractions @ np.arange(len(indices))) if good else np.nan
        )
    for name, value in (specifications or {}).items():
        if name != "vehicle_id":
            out["spec__" + name] = "__MISSING__" if pd.isna(value) else str(value)
    return out


def reserve(labels: pd.DataFrame) -> tuple[set, set]:
    """Exclude all 5,000 vehicles seen in v1 from the new final reserve."""
    old = set(labels.sample(n=min(5000, len(labels)), random_state=42).vehicle_id)
    remaining = labels[~labels.vehicle_id.isin(old)]
    # Chosen solely from IDs before feature/model inspection, not stratified by outcome.
    held = set(remaining.sample(frac=0.20, random_state=20261212).vehicle_id)
    return set(labels.vehicle_id) - held, held


def make_rows(frame, specs, labels, training):
    indexed = labels.set_index("vehicle_id")
    rows = []
    excluded = 0
    for number, (vid, h) in enumerate(frame.groupby("vehicle_id", sort=True)):
        if number % 500 == 0:
            print("vehicles", number, flush=True)
        h = h.sort_values("time_step").reset_index(drop=True)
        # Random readouts reproduce prefix prediction better than always including end of life.
        rng = np.random.default_rng(SEED + int(vid))
        positions = np.sort(
            rng.choice(len(h), size=min(4 if training else 1, len(h)), replace=False)
        )
        accepted = []
        for pos in positions:
            lab = indexed.loc[vid]
            y = label(
                float(h.time_step.iloc[pos]),
                float(lab.length_of_study_time_step),
                int(lab.in_study_repair),
            )
            if y is None:
                excluded += 1
                continue
            x = extract(h.iloc[: pos + 1], specs.loc[vid].to_dict())
            accepted.append(
                {
                    **x,
                    "vehicle_id": int(vid),
                    "time_step": float(h.time_step.iloc[pos]),
                    "target": y,
                }
            )
        for row in accepted:
            rows.append({**row, "weight": 1 / len(accepted)})
    if not rows:
        raise ValueError("No eligible observations")
    return pd.DataFrame(rows), excluded


def read_selected(path, ids):
    pieces = []
    for chunk in pd.read_csv(path, chunksize=25000):
        part = chunk[chunk.vehicle_id.isin(ids)]
        if not part.empty:
            pieces.append(part)
    if not pieces:
        raise ValueError("No readouts for selected IDs")
    frame = pd.concat(pieces, ignore_index=True)
    if frame.duplicated(["vehicle_id", "time_step"]).any():
        raise ValueError("Duplicate readouts")
    return frame


def prepare(raw: Path, out: Path, max_train: int = 5000):
    labels = pd.read_csv(raw / "train_tte.csv")
    if labels.vehicle_id.duplicated().any():
        raise ValueError("Duplicate vehicle labels")
    train, holdout = reserve(labels)
    if not holdout:
        raise ValueError("No unused vehicles available for an independent reserve")
    ordered = pd.Series(sorted(train)).sample(frac=1, random_state=42).tolist()
    selected = set(ordered[:max_train] if max_train else ordered)
    val_labels = pd.read_csv(raw / "validation_labels.csv").set_index("vehicle_id")
    if (
        not val_labels.index.is_unique
        or not val_labels.class_label.isin(range(5)).all()
    ):
        raise ValueError("Invalid validation labels")
    if (selected | holdout) & set(val_labels.index):
        raise ValueError("Overlapping official IDs")
    out.mkdir(parents=True, exist_ok=True)
    protocol = {
        "seed": 42,
        "train_ids": sorted(selected),
        "reserved_ids": sorted(holdout),
        "v1_5000_excluded_from_reserve": True,
        "max_train": max_train,
        "landmarks_per_training_vehicle": 4,
        "task": "repair_within_48_anonymized_steps",
        "official_test_read": False,
    }
    (out / "protocol.json").write_text(json.dumps(protocol, indent=2), newline="\n")
    specs = pd.read_csv(raw / "train_specifications.csv").set_index("vehicle_id")
    if not specs.index.is_unique:
        raise ValueError("Duplicate specifications")
    quality = {}
    for name, ids in [("fit", selected), ("holdout", holdout)]:
        print(name, flush=True)
        frame = read_selected(raw / "train_operational_readouts.csv", ids)
        result, excluded = make_rows(frame, specs, labels, name == "fit")
        result.to_parquet(out / f"{name}.parquet", index=False)
        quality[name] = {
            "vehicles": int(result.vehicle_id.nunique()),
            "examples": len(result),
            "positives": int(result.target.sum()),
            "censored_landmarks_excluded": excluded,
        }
    frame = read_selected(
        raw / "validation_operational_readouts.csv", set(val_labels.index)
    )
    specs = pd.read_csv(raw / "validation_specifications.csv").set_index("vehicle_id")
    if not specs.index.is_unique:
        raise ValueError("Duplicate validation specifications")
    rows = []
    for vid, h in frame.groupby("vehicle_id", sort=True):
        x = extract(h, specs.loc[vid].to_dict())
        rows.append(
            {
                **x,
                "vehicle_id": int(vid),
                "time_step": float(h.time_step.max()),
                "target": int(val_labels.loc[vid, "class_label"] > 0),
                "weight": 1.0,
            }
        )
    result = pd.DataFrame(rows)
    result.to_parquet(out / "validation.parquet", index=False)
    quality["validation"] = {
        "vehicles": len(result),
        "positives": int(result.target.sum()),
    }
    (out / "quality.json").write_text(json.dumps(quality, indent=2), newline="\n")
    print(json.dumps(quality, indent=2))


def scores(y, p, t):
    tn, fp, fn, tp = map(int, confusion_matrix(y, p >= t, labels=[0, 1]).ravel())
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return {
        "average_precision": float(average_precision_score(y, p)),
        "precision": precision,
        "recall": recall,
        "f2": 5 * precision * recall / (4 * precision + recall)
        if precision + recall
        else 0.0,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": tn,
    }


def choose_threshold(y, p):
    precision, recall, t = precision_recall_curve(y, p)
    eligible = np.flatnonzero((recall[:-1] >= 0.8) & (precision[:-1] >= 0.2))
    if len(eligible):
        j = eligible[np.argmax(precision[:-1][eligible])]
    else:
        f2 = np.divide(
            5 * precision[:-1] * recall[:-1],
            4 * precision[:-1] + recall[:-1],
            out=np.zeros(len(t)),
            where=(4 * precision[:-1] + recall[:-1]) > 0,
        )
        j = int(np.argmax(f2))
    threshold = float(t[j])
    m = scores(y, p, threshold)
    return threshold, m, bool(m["recall"] >= 0.8 and m["precision"] >= 0.2)


def fit_pipeline(frame, columns, leaves):
    categorical = [c for c in columns if c.startswith("spec__")]
    numeric = [c for c in columns if c not in categorical]
    transform = ColumnTransformer(
        [
            ("numeric", SimpleImputer(keep_empty_features=True), numeric),
            (
                "specs",
                OneHotEncoder(
                    handle_unknown="ignore", sparse_output=False, min_frequency=20
                ),
                categorical,
            ),
        ]
    )
    model = make_pipeline(
        transform,
        HistGradientBoostingClassifier(
            max_iter=180,
            max_leaf_nodes=leaves,
            min_samples_leaf=30,
            l2_regularization=5,
            early_stopping=False,
            class_weight="balanced",
            random_state=42,
        ),
    )
    model.fit(
        frame[columns],
        frame.target,
        histgradientboostingclassifier__sample_weight=frame.weight,
    )
    return model


def train(data, out, uri):
    import mlflow

    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment("scania-risk48-v2")
    fit = pd.read_parquet(data / "fit.parquet")
    val = pd.read_parquet(data / "validation.parquet")
    if fit.target.nunique() != 2 or val.target.nunique() != 2:
        raise ValueError("Both classes required")
    columns = sorted(set(fit.columns) - DROP)
    out.mkdir(parents=True, exist_ok=True)
    summaries = []
    for leaves in [15, 31]:
        with mlflow.start_run(run_name=f"histogram-rates-specs-leaves{leaves}") as run:
            model = fit_pipeline(fit, columns, leaves)
            p = model.predict_proba(val[columns])[:, 1]
            threshold, m, accepted = choose_threshold(val.target, p)
            name = f"candidate-{leaves}.joblib"
            joblib.dump(
                {
                    "model": model,
                    "columns": columns,
                    "threshold": threshold,
                    "feature_schema": 2,
                    "status": "RESEARCH_ONLY",
                    "task": "repair_within_48_anonymized_steps",
                },
                out / name,
            )
            mlflow.log_params(
                {
                    "seed": 42,
                    "max_leaf_nodes": leaves,
                    "feature_schema": 2,
                    "selection_metric": "validation average_precision",
                    "threshold_policy": "meet recall .8 precision .2 else experimental maximum F2",
                    "scope": "RESEARCH_ONLY",
                }
            )
            for file in ["fit.parquet", "validation.parquet"]:
                with (data / file).open("rb") as f:
                    digest = hashlib.file_digest(f, "sha256").hexdigest()
                mlflow.log_param(file + "_sha256", digest)
            mlflow.log_metrics({"validation_" + k: v for k, v in m.items()})
            mlflow.log_artifact(str(data / "protocol.json"))
            mlflow.log_artifact(str(Path(__file__)))
            mlflow.log_artifact(str(out / name), artifact_path="model")
            summaries.append(
                {
                    "run_id": run.info.run_id,
                    "artifact_path": "model/" + name,
                    "threshold": threshold,
                    "accepted": accepted,
                    **m,
                }
            )
    # Fixed family comparison by AP. No search on holdout and no production alias.
    qualified = [s for s in summaries if s["accepted"]]
    best = max(qualified or summaries, key=lambda s: s["average_precision"])
    client = mlflow.MlflowClient()
    name = "scania-risk48-v2"
    try:
        client.get_registered_model(name)
    except mlflow.exceptions.MlflowException:
        client.create_registered_model(name)
    version = client.create_model_version(
        name=name, source=f"runs:/{best['run_id']}/model", run_id=best["run_id"]
    )
    selection = {
        "name": name,
        "version": str(version.version),
        "tracking_uri": uri,
        "status": "RESEARCH_ONLY",
        "feature_schema": 2,
        **best,
    }
    (out / "validation.json").write_text(json.dumps(summaries, indent=2), newline="\n")
    (out / "selection.json").write_text(json.dumps(selection, indent=2), newline="\n")
    print(json.dumps(selection, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["prepare", "train"])
    parser.add_argument("--raw", type=Path, default=Path("data/raw/scania"))
    parser.add_argument("--data", type=Path, default=Path("data/processed/scania-v2"))
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-v2"))
    parser.add_argument("--max-train-vehicles", type=int, default=5000)
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    args = parser.parse_args()
    if args.step == "prepare":
        prepare(args.raw, args.data, args.max_train_vehicles)
    else:
        train(args.data, args.out, args.uri)
