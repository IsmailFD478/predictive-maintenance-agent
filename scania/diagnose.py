"""Read-only diagnosis of weak SCANIA predictive performance (no training).

Uses only development data: official train (raw + V1/V2 processed examples) and official
validation. Never reads the official test files nor data/processed/scania-v2/holdout.parquet
(holdout membership is taken from the ID list in protocol.json, without its observations).
Existing models are loaded from their DVC-tracked joblib files for inference only.
Writes to a new folder and refuses to overwrite.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, roc_auc_score

from scania.data import FORBIDDEN, target48

RAW = Path("data/raw/scania")
V1 = Path("data/processed/scania")
V2 = Path("data/processed/scania-v2")
SEED = 20261214
WINDOWS = {1: (24, 48), 2: (12, 24), 3: (6, 12), 4: (0, 6)}  # official class windows


def _guard(path: Path) -> Path:
    """Refuse the official test (test_*.csv, test.parquet, ...) and the V2 holdout,
    before any file is opened."""
    name = Path(path).name.lower()
    if name.startswith("test") or "holdout" in name:
        raise PermissionError(f"Refusing to read {path}")
    return Path(path)


def read_csv(path, **kw):
    return pd.read_csv(_guard(Path(path)), **kw)


def read_parquet(path, **kw):
    return pd.read_parquet(_guard(Path(path)), **kw)


def readout_times(split: str) -> pd.DataFrame:
    """vehicle_id and time_step only, read in chunks (light on memory)."""
    parts = [
        c
        for c in read_csv(
            RAW / f"{split}_operational_readouts.csv",
            usecols=["vehicle_id", "time_step"],
            chunksize=200000,
        )
    ]
    return pd.concat(parts, ignore_index=True)


def window_class(gap: float) -> int:
    """Official validation classes from the gap to failure (boundaries not specified
    officially; half-open windows assumed here)."""
    if gap > 48:
        return 0
    for k, (lo, hi) in WINDOWS.items():
        if lo <= gap <= hi if k == 4 else lo < gap <= hi:
            return k
    return 0


def bootstrap(y, scores: dict, n=1000, seed=SEED):
    """Paired bootstrap over vehicles (one row per vehicle)."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    out = {k: [] for k in scores}
    diffs = []
    keys = list(scores)
    for _ in range(n):
        i = rng.integers(0, len(y), len(y))
        if y[i].sum() == 0:
            continue
        vals = {k: average_precision_score(y[i], np.asarray(s)[i]) for k, s in scores.items()}
        for k in keys:
            out[k].append(vals[k])
        if len(keys) >= 2:
            diffs.append(vals[keys[0]] - vals[keys[1]])
    q = lambda a: [float(np.percentile(a, 2.5)), float(np.percentile(a, 97.5))]  # noqa: E731
    res = {k: q(v) for k, v in out.items()}
    if diffs:
        res[f"{keys[0]}_minus_{keys[1]}"] = q(diffs)
    return res


def ranking(y, p):
    y, p = np.asarray(y), np.asarray(p)
    order = np.argsort(-p, kind="stable")
    res = {
        "average_precision": float(average_precision_score(y, p)),
        "roc_auc": float(roc_auc_score(y, p)),
        "base_rate": float(y.mean()),
    }
    for frac in (0.01, 0.05, 0.10, 0.20):
        k = max(1, int(round(frac * len(y))))
        tp = int(y[order[:k]].sum())
        res[f"top{int(frac * 100)}pct"] = {
            "flagged": k,
            "tp": tp,
            "precision": tp / k,
            "recall": tp / int(y.sum()),
        }
    return res


def section_target(out: dict):
    tte = read_csv(RAW / "train_tte.csv")
    times = readout_times("train")
    g = times.groupby("vehicle_id").time_step.agg(["min", "max", "count"])
    m = tte.set_index("vehicle_id").join(g, how="inner")
    m["end_minus_last"] = m.length_of_study_time_step - m["max"]
    rep, cen = m[m.in_study_repair == 1], m[m.in_study_repair == 0]
    desc = lambda s: {k: float(v) for k, v in s.describe().items()}  # noqa: E731
    val = read_csv(RAW / "validation_labels.csv")
    out["target"] = {
        "train_vehicles": len(m),
        "train_repair_rate": float(tte.in_study_repair.mean()),
        "end_minus_last_readout_repaired": desc(rep.end_minus_last),
        "end_minus_last_readout_censored": desc(cen.end_minus_last),
        "share_last_readout_after_end": float((m.end_minus_last < 0).mean()),
        "validation_class_counts": {
            str(k): int(v) for k, v in val.class_label.value_counts().sort_index().items()
        },
        "validation_positive_rate_classes_1_4": float((val.class_label > 0).mean()),
    }
    # Readout density before repair, per official window (repaired train vehicles).
    rt = times.merge(
        tte[tte.in_study_repair == 1][["vehicle_id", "length_of_study_time_step"]],
        on="vehicle_id",
    )
    gap = rt.length_of_study_time_step - rt.time_step
    cls = gap.map(window_class)
    out["target"]["repaired_train_readouts_by_window"] = {
        str(k): int(v) for k, v in cls.value_counts().sort_index().items()
    }
    # Emulate the official validation construction on train: one uniformly random
    # readout per vehicle, official classes for repaired vehicles, class 0 otherwise.
    rng = np.random.default_rng(SEED)
    pick = times.groupby("vehicle_id").time_step.apply(lambda s: s.iloc[rng.integers(len(s))])
    e = tte.set_index("vehicle_id").join(pick.rename("t"), how="inner")
    gap = e.length_of_study_time_step - e.t
    emu = np.where(e.in_study_repair == 1, gap.map(window_class), 0)
    ours = [
        target48(t, end, ev)
        for t, end, ev in zip(e.t, e.length_of_study_time_step, e.in_study_repair, strict=True)
    ]
    ours = pd.Series(ours, index=e.index)
    out["target"]["emulated_validation_on_train"] = {
        "class_counts": {
            str(k): int(v) for k, v in pd.Series(emu).value_counts().sort_index().items()
        },
        "positive_rate": float((emu > 0).mean()),
        "our_label_excluded_rate": float(ours.isna().mean()),
        "agreement_where_defined": float(
            ((ours.dropna() == 1) == (pd.Series(emu, index=e.index)[ours.notna()] > 0)).mean()
        ),
    }
    return m


def section_leakage(out: dict, m: pd.DataFrame):
    tte_ids = set(read_csv(RAW / "train_tte.csv", usecols=["vehicle_id"]).vehicle_id)
    val_ids = set(read_csv(RAW / "validation_labels.csv", usecols=["vehicle_id"]).vehicle_id)
    v1_tr = set(read_parquet(V1 / "train.parquet", columns=["vehicle_id"]).vehicle_id)
    v1_va = read_parquet(V1 / "validation.parquet", columns=["vehicle_id"]).vehicle_id
    v2_fit = set(read_parquet(V2 / "fit.parquet", columns=["vehicle_id"]).vehicle_id)
    v2_va = read_parquet(V2 / "validation.parquet", columns=["vehicle_id"]).vehicle_id
    protocol = json.loads((V2 / "protocol.json").read_text())
    reserved = set(protocol["reserved_ids"])
    cols = {}
    for name, path in [("v1_gradient", "artifacts/scania/gradient.joblib")]:
        cols[name] = joblib.load(path)["columns"]
    v2b = joblib.load("artifacts/scania-v2/candidate-31.joblib")
    cols["v2_candidate31"] = v2b["columns"]
    bad = {
        k: sorted(
            c for c in v if c.split("__")[0] in FORBIDDEN | {"time_step", "weight", "vehicle_id"}
        )
        for k, v in cols.items()
    }
    out["leakage"] = {
        "train_validation_overlap": len(tte_ids & val_ids),
        "v1_train_subset_of_train": v1_tr <= tte_ids,
        "v1_train_validation_overlap": len(v1_tr & val_ids),
        "v1_validation_unique_vehicles": bool(v1_va.is_unique),
        "v2_fit_reserved_overlap": len(v2_fit & reserved),
        "v2_fit_validation_overlap": len(v2_fit & val_ids),
        "v2_validation_unique_vehicles": bool(v2_va.is_unique),
        "forbidden_columns_in_models": bad,
        "time_columns_in_models": {
            k: [c for c in v if c in ("age", "history_count")] for k, v in cols.items()
        },
        "note": "Causality of features (prefix up to the landmark) is enforced in code "
        "(features(h.iloc[:pos + 1])) and by unit tests; checked again below on raw data.",
    }


def section_shift(out: dict):
    tr = read_parquet(
        V1 / "train.parquet",
        columns=["vehicle_id", "time_step", "target", "weight", "age", "history_count"],
    )
    va = read_parquet(
        V1 / "validation.parquet",
        columns=["vehicle_id", "time_step", "target", "age", "history_count"],
    )
    tr["is_last"] = tr.groupby("vehicle_id").time_step.transform("max") == tr.time_step
    q = lambda s: {p: float(s.quantile(p / 100)) for p in (10, 25, 50, 75, 90)}  # noqa: E731
    res = {"v1_train_examples": len(tr), "v1_train_positive_rate": float(tr.target.mean())}
    for name, df in [("train_v1", tr), ("validation", va)]:
        for y in (0, 1):
            d = df[df.target == y]
            res[f"{name}_y{y}"] = {
                "n": len(d),
                "age": q(d.age),
                "history_count": q(d.history_count),
            }
    res["train_v1_positives_that_are_vehicle_last_readout"] = float(
        tr[tr.target == 1].is_last.mean()
    )
    res["train_v1_negatives_that_are_vehicle_last_readout"] = float(
        tr[tr.target == 0].is_last.mean()
    )
    # Rank power of the time variables alone (no fitting: raw value as score).
    single = {}
    for name, df in [("train_v1", tr), ("validation", va)]:
        w = df.weight if "weight" in df else None
        for col in ("age", "history_count"):
            single[f"{name}_{col}"] = {
                "ap": float(average_precision_score(df.target, df[col], sample_weight=w)),
                "roc_auc": float(roc_auc_score(df.target, df[col], sample_weight=w)),
            }
    res["single_variable_ranking"] = single
    fit = read_parquet(V2 / "fit.parquet", columns=["vehicle_id", "time_step", "target", "weight"])
    fit["is_last"] = fit.groupby("vehicle_id").time_step.transform("max") == fit.time_step
    res["v2_fit_positive_rate"] = float(fit.target.mean())
    res["v2_fit_positives_that_are_vehicle_last_landmark"] = float(
        fit[fit.target == 1].is_last.mean()
    )
    out["shift"] = res


def section_ranking(out: dict):
    va1 = read_parquet(V1 / "validation.parquet")
    va2 = read_parquet(V2 / "validation.parquet")
    labels = read_csv(RAW / "validation_labels.csv").set_index("vehicle_id").class_label
    models = {
        "v1_gradient": ("artifacts/scania/gradient.joblib", va1),
        "v1_logistic": ("artifacts/scania/logistic.joblib", va1),
        "v2_candidate31": ("artifacts/scania-v2/candidate-31.joblib", va2),
        "v2_candidate15": ("artifacts/scania-v2/candidate-15.joblib", va2),
    }
    preds, res = {}, {}
    for name, (path, df) in models.items():
        b = joblib.load(path)
        p = b["model"].predict_proba(df[b["columns"]])[:, 1]
        s = pd.Series(p, index=df.vehicle_id.to_numpy())
        preds[name] = s
        y = df.target.to_numpy()
        r = ranking(y, p)
        thr = b.get("threshold")
        if thr is not None:
            flag = p >= thr
            r["threshold"] = {
                "value": float(thr),
                "flagged": int(flag.sum()),
                "tp": int((flag & (y == 1)).sum()),
            }
        cls = labels.reindex(df.vehicle_id).to_numpy()
        r["roc_auc_by_class_vs_class0"] = {
            str(k): float(
                roc_auc_score(
                    np.r_[np.zeros((cls == 0).sum()), np.ones((cls == k).sum())],
                    np.r_[p[cls == 0], p[cls == k]],
                )
            )
            for k in (1, 2, 3, 4)
        }
        dec = pd.qcut(pd.Series(p).rank(method="first"), 10, labels=False)
        r["calibration_deciles"] = [
            {"mean_score": float(p[dec == d].mean()), "observed_rate": float(y[dec == d].mean())}
            for d in range(10)
        ]
        r["score_quantiles"] = {q: float(np.quantile(p, q / 100)) for q in (50, 90, 99)}
        res[name] = r
    ids = preds["v1_gradient"].index
    y = va1.set_index("vehicle_id").target.reindex(ids).to_numpy()
    res["bootstrap_ap_95ci"] = bootstrap(
        y,
        {
            "v1_gradient": preds["v1_gradient"].to_numpy(),
            "v2_candidate31": preds["v2_candidate31"].reindex(ids).to_numpy(),
        },
    )
    # In-sample ranking on the training examples (overfit / construction gap).
    tr1 = read_parquet(V1 / "train.parquet")
    b = joblib.load("artifacts/scania/gradient.joblib")
    res["v1_gradient_in_sample"] = {
        "ap": float(
            average_precision_score(
                tr1.target,
                b["model"].predict_proba(tr1[b["columns"]])[:, 1],
                sample_weight=tr1.weight,
            )
        ),
        "base_rate_weighted": float(np.average(tr1.target, weights=tr1.weight)),
    }
    del tr1
    fit = read_parquet(V2 / "fit.parquet")
    b = joblib.load("artifacts/scania-v2/candidate-31.joblib")
    res["v2_candidate31_in_sample"] = {
        "ap": float(
            average_precision_score(
                fit.target,
                b["model"].predict_proba(fit[b["columns"]])[:, 1],
                sample_weight=fit.weight,
            )
        ),
        "base_rate_weighted": float(np.average(fit.target, weights=fit.weight)),
    }
    out["ranking"] = res


def section_causality(out: dict, n=20):
    """Recompute V1 features for a few validation vehicles from raw readouts."""
    from scania.data import features

    va = read_parquet(V1 / "validation.parquet")
    ids = set(va.vehicle_id.sample(n=n, random_state=SEED))
    raw = pd.concat(
        c[c.vehicle_id.isin(ids)]
        for c in read_csv(RAW / "validation_operational_readouts.csv", chunksize=50000)
    )
    worst = 0.0
    for vid, h in raw.groupby("vehicle_id"):
        f = features(h.drop(columns="vehicle_id"))
        row = va[va.vehicle_id == vid].iloc[0]
        a = np.array([f[c] for c in f], dtype=float)
        b = row[list(f)].to_numpy(dtype=float)
        both = np.isfinite(a) & np.isfinite(b)
        if (np.isfinite(a) != np.isfinite(b)).any():
            worst = float("inf")
        worst = max(worst, float(np.max(np.abs(a[both] - b[both]), initial=0)))
    out["consistency"] = {"vehicles": len(ids), "max_abs_diff_recomputed_vs_parquet": worst}


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=Path("artifacts/scania-diagnostic"))
    a = p.parse_args()
    if a.out.exists() and any(a.out.iterdir()):
        raise FileExistsError(f"{a.out} exists; refusing to overwrite")
    a.out.mkdir(parents=True, exist_ok=True)
    sha = hashlib.sha256(Path("artifacts/scania/gradient.joblib").read_bytes()).hexdigest()
    out = {
        "v1_gradient_sha256": sha,
        "seed": SEED,
        "official_test_read": False,
        "holdout_read": False,
    }
    m = section_target(out)
    section_leakage(out, m)
    section_shift(out)
    section_ranking(out)
    section_causality(out)
    (a.out / "diagnostic.json").write_text(
        json.dumps(out, indent=2, default=str), newline="\n", encoding="utf-8"
    )
    print(json.dumps(out, indent=2, default=str))


if __name__ == "__main__":
    main()
