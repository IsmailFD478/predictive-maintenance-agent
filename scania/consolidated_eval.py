"""Consolidated comparison LR / C1 / R: 15 out-of-fold fits + 1 determinism check.

Protocol: docs/SCANIA_PROTOCOLE_CONSOLIDE.md (sections 3-5, weighting precision of section 8),
fixed before execution. Reads only data/processed/scania-dev-consolidated/ after checking its
SHA-256 manifest, plus the v1 vehicle IDs (for a descriptive split of the metrics). Fits run
sequentially with at most two threads; the run stops if the process exceeds 6 GB or if the
machine's available memory falls below 1.5 GB. Saves and registers no model. Never reads the
official validation, the official test or the v2 holdout.
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "2"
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
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from scania.construction import sha256
from scania.diagnose import V1, read_parquet
from scania.early_stopping import REFERENCE

PREP = Path("data/processed/scania-dev-consolidated")
CONFIGS = ("LR", "C1", "R")
FOLDS = 5
SEED = 42
CHECK_SEED = 1
BOOTSTRAP = 2000
BOOTSTRAP_SEED = 20261222
CI = (1.25, 98.75)  # Bonferroni for two decisional comparisons
TOP = (0.01, 0.05, 0.10, 0.20)
MEMORY_LIMIT_MB = 6000
MIN_AVAILABLE_MB = 1500
EXPERIMENT = "scania-risk48-dev-consolidated"


class BlockMedianImputer:
    """SimpleImputer(strategy="median", keep_empty_features=True) fitted on column blocks.

    Column medians are independent, so fitting the same SimpleImputer on blocks of columns
    gives the same statistics and the same output (tested bit for bit) while the temporary
    masked-sort memory of np.ma.median is bounded by one block instead of the whole matrix.
    Transformation is done in place on the caller's (private) array.
    """

    def __init__(self, block: int = 40):
        self.block = block

    def get_params(self, deep=True):
        return {"block": self.block}

    def set_params(self, **params):
        self.block = params.get("block", self.block)
        return self

    def _blocks(self, n):
        return [slice(i, min(i + self.block, n)) for i in range(0, n, self.block)]

    def fit(self, X, y=None):
        X = np.asarray(X)
        self.parts_ = [
            SimpleImputer(strategy="median", keep_empty_features=True).fit(X[:, s])
            for s in self._blocks(X.shape[1])
        ]
        self.statistics_ = np.concatenate([p.statistics_ for p in self.parts_])
        self.n_features_in_ = X.shape[1]
        return self

    def transform(self, X):
        X = np.asarray(X)
        if X.dtype != np.float64 or X.shape[1] != self.n_features_in_:
            raise ValueError("Expected the float64 matrix seen in fit")
        for s, part in zip(self._blocks(X.shape[1]), self.parts_, strict=True):
            X[:, s] = part.transform(X[:, s])
        return X

    def fit_transform(self, X, y=None):
        return self.fit(X).transform(X)


def make_model(name: str, seed: int = SEED, low_copy: bool = False):
    """Fixed configurations; class_weight=None everywhere (weights passed explicitly).

    low_copy (amendment, LR only): median imputation fitted by column blocks and applied in
    place, standardisation in place; same statistics, solver, precision and parameters,
    identical results (tested).
    """
    if name == "LR":
        return make_pipeline(
            BlockMedianImputer()
            if low_copy
            else SimpleImputer(strategy="median", keep_empty_features=True),
            StandardScaler(copy=not low_copy),
            LogisticRegression(C=1.0, solver="lbfgs", max_iter=1000),
        )
    params = {
        "C1": {"max_iter": 100, "max_leaf_nodes": 15, "l2_regularization": 1},
        "R": {
            "learning_rate": 0.05,
            "max_iter": 200,
            "max_leaf_nodes": 7,
            "min_samples_leaf": 100,
            "l2_regularization": 10,
        },
    }[name]
    return make_pipeline(
        SimpleImputer(keep_empty_features=True),
        HistGradientBoostingClassifier(
            **params, early_stopping=False, class_weight=None, random_state=seed
        ),
    )


def fit_weights(vehicle_weight, y) -> np.ndarray:
    """Vehicle weight x n / (2 n_c), n_c = raw row count of class c in the learning rows.

    Same formula as sklearn's class_weight="balanced" in HistGradientBoostingClassifier
    (compute_sample_weight on raw labels), applied once and identically to every model.
    """
    y = np.asarray(y).astype(int)
    counts = np.bincount(y, minlength=2)
    if (counts == 0).any():
        raise ValueError("Both classes are needed in the learning rows")
    return np.asarray(vehicle_weight, dtype=float) * (len(y) / (2 * counts))[y]


def fit(name, X, y, w, seed=SEED, low_copy=False):
    m = make_model(name, seed, low_copy)
    m.fit(X, y, **{f"{m.steps[-1][0]}__sample_weight": fit_weights(w, y)})
    return m


def load_features(path: Path, cols: list, batch=10000):
    """Keys and a float64 feature matrix filled batch by batch (no full pandas copy)."""
    import pyarrow as pa
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    names = pf.schema_arrow.names
    if sorted(names[3:]) != cols:
        raise ValueError("Feature columns differ from the v1 schema")
    keys = pf.read(columns=["vehicle_id", "pos"]).to_pandas()
    X = np.empty((pf.metadata.num_rows, len(cols)), dtype=np.float64)
    row = 0
    for b in pf.iter_batches(batch_size=batch, columns=cols):
        part = np.column_stack([b.column(c).to_numpy(zero_copy_only=False) for c in cols])
        X[row : row + len(part)] = part
        row += len(part)
    if row != len(X):
        raise ValueError("Incomplete feature read")
    del pf, b, part
    pa.default_memory_pool().release_unused()
    return pd.MultiIndex.from_frame(keys), X


def memory_guard(where: str) -> dict:
    rss = psutil.Process().memory_info().rss / 2**20
    available = psutil.virtual_memory().available / 2**20
    if rss > MEMORY_LIMIT_MB or available < MIN_AVAILABLE_MB:
        raise MemoryError(f"Stopped at {where}: rss {rss:.0f} MB, available {available:.0f} MB")
    return {"rss_mb": round(rss), "available_mb": round(available)}


class Watchdog:
    """Samples memory during fits; on breach, records the stop and ends the process.

    Finished fits are already saved on disk (partial/), so an emergency stop keeps them.
    """

    def __init__(self, out: Path, period=0.2):
        import threading

        self.out, self.period = out, period
        self.label, self.peak_rss, self.min_available = "start", 0.0, float("inf")
        self.global_peak, self.global_min = 0.0, float("inf")
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self):
        self._thread.start()
        return self

    def reset(self, label):
        self.label, self.peak_rss, self.min_available = label, 0.0, float("inf")

    def window(self):
        return {"peak_rss_mb": round(self.peak_rss), "min_available_mb": round(self.min_available)}

    def stop(self):
        self._stop.set()
        self._thread.join()

    def _run(self):
        proc = psutil.Process()
        while not self._stop.is_set():
            rss = proc.memory_info().rss / 2**20
            available = psutil.virtual_memory().available / 2**20
            self.peak_rss, self.min_available = (
                max(self.peak_rss, rss),
                min(self.min_available, available),
            )
            self.global_peak = max(self.global_peak, rss)
            self.global_min = min(self.global_min, available)
            if rss > MEMORY_LIMIT_MB or available < MIN_AVAILABLE_MB:
                (self.out / "STOPPED.json").write_text(
                    json.dumps(
                        {
                            "during": self.label,
                            "rss_mb": round(rss),
                            "available_mb": round(available),
                            "limits": {
                                "process_mb": MEMORY_LIMIT_MB,
                                "min_available_mb": MIN_AVAILABLE_MB,
                            },
                        },
                        indent=2,
                    ),
                    newline="\n",
                )
                print(
                    f"STOPPED during {self.label}: rss {rss:.0f} MB, available {available:.0f} MB",
                    flush=True,
                )
                os._exit(3)
            self._stop.wait(self.period)


def top_k(y, p, share):
    k = int(np.ceil(share * len(y)))
    idx = np.argsort(-p, kind="stable")[:k]
    hits = int(y[idx].sum())
    return {"k": k, "precision": hits / k, "recall": hits / max(int(y.sum()), 1)}, idx


def metrics(ev: pd.DataFrame, p: np.ndarray) -> dict:
    y = ev.target.to_numpy()
    out = {
        "ap": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "spearman_score_age": float(spearmanr(p, ev.time_step).statistic),
    }
    tops = {}
    for s in TOP:
        out[f"top{int(s * 100)}"], tops[s] = top_k(y, p, s)
    neg = y == 0
    for k in (1, 2, 3, 4):
        pos = (y == 1) & (ev.window_class.to_numpy() == k)
        sel = neg | pos
        out[f"window{k}"] = {
            "positives": int(pos.sum()),
            "roc_auc": float(roc_auc_score(y[sel], p[sel])) if pos.any() else None,
            **{
                f"recall_top{int(s * 100)}": float(np.isin(np.flatnonzero(pos), tops[s]).mean())
                for s in TOP[1:]
            },
        }
    for key, groups in (
        ("by_fold", ev.fold),
        ("by_age_quartile", ev.age_quartile),
        ("by_v1", ev.is_v1),
    ):
        out[key] = {
            str(g): {
                "vehicles": int(m.sum()),
                "positives": int(y[m].sum()),
                "ap": float(average_precision_score(y[m], p[m])) if y[m].any() else None,
            }
            for g in sorted(groups.unique())
            for m in [(groups == g).to_numpy()]
        }
    return out


def errors(ev: pd.DataFrame, p: np.ndarray) -> dict:
    """Descriptive error analysis fixed in the protocol (section 5)."""
    y = ev.target.to_numpy()
    _, top5 = top_k(y, p, 0.05)
    _, top20 = top_k(y, p, 0.20)
    in5, in20 = np.zeros(len(y), bool), np.zeros(len(y), bool)
    in5[top5], in20[top20] = True, True
    fp, tn = in5 & (y == 0), ~in5 & (y == 0)
    fn = ~in20 & (y == 1)

    def describe(m):
        d = ev[m]
        return {
            "n": int(m.sum()),
            "median_age": float(d.time_step.median()),
            "median_readouts": float(d.readouts.median()),
            "repaired_later": int((d.repaired == 1).sum()),
            "never_repaired": int((d.repaired == 0).sum()),
        }

    return {
        "false_positives_top5": describe(fp),
        "true_negatives_outside_top5": describe(tn),
        "false_negatives_outside_top20": {
            **describe(fn),
            "by_window_class": {
                str(k): int(v) for k, v in ev[fn].window_class.value_counts().sort_index().items()
            },
        },
        "top5_vehicle_ids": ev.vehicle_id.to_numpy()[top5].tolist(),
    }


def paired_bootstrap(y, a, b, n=BOOTSTRAP, seed=BOOTSTRAP_SEED, ci=CI):
    """AP(b) - AP(a), resampling vehicles (one row each); same draws for every comparison."""
    rng = np.random.default_rng(seed)
    d = []
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum():
            d.append(average_precision_score(y[i], b[i]) - average_precision_score(y[i], a[i]))
    lo, hi = np.percentile(d, ci)
    point = float(average_precision_score(y, b) - average_precision_score(y, a))
    verdict = "positive" if lo > 0 else "negative" if hi < 0 else "inconclusive"
    return {
        "point": point,
        "ci": [float(lo), float(hi)],
        "ci_level": ci[1] - ci[0],
        "resamples": len(d),
        "verdict": verdict,
    }


def select(comparisons: dict) -> dict:
    """Pre-registered rule; changes only the experimental reference, never the deployed model."""
    a, b = comparisons["R_minus_C1"]["verdict"], comparisons["C1_minus_LR"]["verdict"]
    reference = "R" if a == "positive" else "C1"
    notes = []
    if b == "negative":
        notes.append("LR better than C1: reported, LR proposed as reference, team decides")
    elif b == "inconclusive":
        notes.append("gradient boosting showed no gain over LR (not equivalence)")
    return {"experimental_reference": reference, "notes": notes, "promoted_or_registered": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--prep", type=Path, default=PREP)
    parser.add_argument("--out", type=Path, default=Path("artifacts/scania-dev-consolidated"))
    parser.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    args = parser.parse_args()
    if args.out.exists() and any(args.out.iterdir()):
        raise FileExistsError(f"{args.out} exists; refusing to overwrite")
    manifest = json.loads((args.prep / "manifest.json").read_text())
    for name, digest in manifest["outputs_sha256"].items():
        if sha256(args.prep / name) != digest:
            raise ValueError(f"{name} differs from the frozen preparation")
    import mlflow

    t0 = time.perf_counter()
    cols = list(joblib.load(REFERENCE)["columns"])
    key, X_all = load_features(args.prep / "features.parquet", cols)
    folds = pd.read_csv(args.prep / "folds.csv").set_index("vehicle_id").fold
    inst = pd.read_parquet(args.prep / "instants.parquet")
    inst = inst[inst.included].sort_values(["vehicle_id", "pos"]).reset_index(drop=True)
    ev = pd.read_parquet(args.prep / "evaluation.parquet").sort_values("vehicle_id")
    ev = ev.reset_index(drop=True)
    ev["fold"] = ev.vehicle_id.map(folds).astype(int)
    ev["is_v1"] = ev.vehicle_id.isin(
        set(read_parquet(V1 / "train.parquet", columns=["vehicle_id"]).vehicle_id)
    )
    ev["age_quartile"] = pd.qcut(ev.time_step, 4, labels=False)
    tr_rows = key.get_indexer(pd.MultiIndex.from_frame(inst[["vehicle_id", "pos"]]))
    ev_rows = key.get_indexer(pd.MultiIndex.from_frame(ev[["vehicle_id", "pos"]]))
    if (tr_rows < 0).any() or (ev_rows < 0).any():
        raise ValueError("Missing features")
    inst_fold = inst.vehicle_id.map(folds).to_numpy()
    y_tr, w_tr = inst.target.astype(int).to_numpy(), inst.weight.to_numpy()
    y = ev.target.to_numpy()
    preds = {c: np.full(len(ev), np.nan) for c in CONFIGS}
    fits = []
    args.out.mkdir(parents=True, exist_ok=True)
    partial = args.out / "partial"
    partial.mkdir()
    dog = Watchdog(args.out).start()
    with threadpool_limits(2):
        for c in CONFIGS:
            for f in range(FOLDS):
                learn = inst_fold != f
                held = (ev.fold == f).to_numpy()
                if set(inst.vehicle_id[learn]) & set(ev.vehicle_id[held]):
                    raise ValueError("Evaluated vehicle in its own training set")
                before = memory_guard(f"{c} fold {f} start")
                dog.reset(f"{c} fold {f}")
                start = time.perf_counter()
                m = fit(c, X_all[tr_rows[learn]], y_tr[learn], w_tr[learn])
                preds[c][held] = m.predict_proba(X_all[ev_rows[held]])[:, 1]
                est = m.steps[-1][1]
                fits.append(
                    {
                        "config": c,
                        "fold": f,
                        "train_examples": int(learn.sum()),
                        "seconds": round(time.perf_counter() - start, 1),
                        "n_iter": int(np.max(est.n_iter_)),
                        **before,
                        **{f"after_{k}": v for k, v in memory_guard(f"{c} fold {f} end").items()},
                        **dog.window(),
                    }
                )
                print(fits[-1], flush=True)
                np.save(partial / f"{c}_fold{f}.npy", preds[c][held])
                (partial / "fits.json").write_text(json.dumps(fits, indent=2), newline="\n")
                del m
        # Determinism check: C1 with another seed on fold 0.
        learn, held = inst_fold != 0, (ev.fold == 0).to_numpy()
        memory_guard("determinism check")
        dog.reset("determinism check")
        p_check = fit("C1", X_all[tr_rows[learn]], y_tr[learn], w_tr[learn], CHECK_SEED)
        p_check = p_check.predict_proba(X_all[ev_rows[held]])[:, 1]
        determinism = float(np.max(np.abs(p_check - preds["C1"][held])))
        determinism_memory = dog.window()
    dog.stop()
    if np.isnan(np.column_stack(list(preds.values()))).any():
        raise ValueError("Missing out-of-fold predictions")
    per_config = {c: metrics(ev, preds[c]) for c in CONFIGS}
    errs = {c: errors(ev, preds[c]) for c in CONFIGS}
    overlap = {
        f"{a}_{b}": len(set(errs[a]["top5_vehicle_ids"]) & set(errs[b]["top5_vehicle_ids"]))
        / len(errs[a]["top5_vehicle_ids"])
        for a, b in (("LR", "C1"), ("C1", "R"), ("LR", "R"))
    }
    comparisons = {
        "R_minus_C1": paired_bootstrap(y, preds["C1"], preds["R"]),
        "C1_minus_LR": paired_bootstrap(y, preds["LR"], preds["C1"]),
        "R_minus_LR_descriptive": paired_bootstrap(y, preds["LR"], preds["R"]),
    }
    lr_iter = [f["n_iter"] for f in fits if f["config"] == "LR"]
    summary = {
        "protocol": "docs/SCANIA_PROTOCOLE_CONSOLIDE.md",
        "git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
        "evaluation_sha256": manifest["outputs_sha256"]["evaluation.parquet"],
        "folds_sha256": manifest["outputs_sha256"]["folds.csv"],
        "evaluation": {"vehicles": len(ev), "positives": int(y.sum()), "rate": float(y.mean())},
        "weights": "vehicle weight x n / (2 n_c), raw counts of each fold's learning rows; "
        "class_weight=None",
        "per_config": per_config,
        "error_analysis": {
            c: {k: v for k, v in e.items() if k != "top5_vehicle_ids"} for c, e in errs.items()
        },
        "top5_overlap_share": overlap,
        "comparisons": comparisons,
        "selection": select(comparisons),
        "c1_determinism_max_abs_diff_fold0": determinism,
        "lr_convergence": {
            "n_iter": lr_iter,
            "max_iter": 1000,
            "converged_all": all(i < 1000 for i in lr_iter),
        },
        "fits": fits,
        "determinism_check_memory": determinism_memory,
        "memory_sampled_during_fits": {
            "peak_rss_mb": round(dog.global_peak),
            "min_available_mb": round(dog.global_min),
            "sampling_period_s": dog.period,
        },
        "total_seconds": round(time.perf_counter() - t0, 1),
        "official_validation_read": False,
        "official_test_read": False,
        "holdout_read": False,
        "models_saved": False,
    }
    out = ev[["vehicle_id", "fold", "time_step", "target", "window_class"]].copy()
    for c in CONFIGS:
        out[c] = preds[c]
    out.to_parquet(args.out / "oof_predictions.parquet", index=False)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), newline="\n")
    mlflow.set_tracking_uri(args.uri)
    mlflow.set_experiment(EXPERIMENT)
    for c in CONFIGS:
        with mlflow.start_run(run_name=c):
            mlflow.log_params(
                {
                    "config": c,
                    "git_commit": summary["git_commit"],
                    "evaluation_sha256": summary["evaluation_sha256"],
                    "weights": "explicit common",
                    "status": "RESEARCH_ONLY",
                    "model_saved": False,
                }
            )
            mlflow.log_metrics({"ap": per_config[c]["ap"], "roc_auc": per_config[c]["roc_auc"]})
    with mlflow.start_run(run_name="summary"):
        for k, v in comparisons.items():
            mlflow.log_metrics(
                {f"{k}_point": v["point"], f"{k}_ci_low": v["ci"][0], f"{k}_ci_high": v["ci"][1]}
            )
        mlflow.log_param("experimental_reference", summary["selection"]["experimental_reference"])
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "comparisons",
                    "selection",
                    "lr_convergence",
                    "c1_determinism_max_abs_diff_fold0",
                    "total_seconds",
                )
            },
            indent=1,
        )
    )


if __name__ == "__main__":
    main()
