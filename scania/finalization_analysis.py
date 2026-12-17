"""Finalisation analysis of the consolidated comparison (read-only, no fit).

Uses only the existing out-of-fold predictions of `scania.consolidated_run`
(artifacts/scania-dev-consolidated-run2/oof_predictions.parquet) and the frozen development
preparation. Describes the errors of the candidate C1 (false positives, false negatives,
distance to repair, subgroups), the alert/recall trade-off for a trigger rule and the
calibration of the scores. Never reads the official validation, the official test or the
v2 holdout; trains, saves and registers nothing.

    python -m scania.finalization_analysis
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import average_precision_score, brier_score_loss

from scania.diagnose import RAW, V1, read_csv, read_parquet

PREP = Path("data/processed/scania-dev-consolidated")
RUN = Path("artifacts/scania-dev-consolidated-run2")
SOURCE_MANIFEST = Path("docs/scania-source-manifest.json")
CANDIDATE = "C1"
BUDGETS = (0.01, 0.02, 0.05, 0.10, 0.15, 0.20, 0.30)
RECALL_TARGETS = (0.5, 0.6, 0.7, 0.8)
GAP_BINS = [0, 6, 12, 24, 48, 96, 192, np.inf]
SMALL = 30  # fewer positives: descriptive only


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 22), b""):
            h.update(block)
    return h.hexdigest()


def top_mask(p: np.ndarray, share: float) -> np.ndarray:
    """Exactly ceil(share * n) highest scores (stable order on ties)."""
    k = int(np.ceil(share * len(p)))
    mask = np.zeros(len(p), bool)
    mask[np.argsort(-p, kind="stable")[:k]] = True
    return mask


def budget_table(y, p, window, budgets=BUDGETS) -> list[dict]:
    """Alerts, precision and recall (overall and per window class) for each alert budget."""
    rows = []
    for b in budgets:
        m = top_mask(p, b)
        row = {
            "alert_share": b,
            "alerts": int(m.sum()),
            "alerts_per_1000": round(1000 * m.mean(), 1),
            "score_threshold": float(p[m].min()),
            "precision": float(y[m].mean()),
            "recall": float(y[m].sum() / y.sum()),
        }
        for w in (1, 2, 3, 4):
            pos = window == w
            row[f"recall_window{w}"] = float(m[pos].mean()) if pos.any() else None
        rows.append(row)
    return rows


def budget_for_recall(y, p, targets=RECALL_TARGETS) -> list[dict]:
    """Smallest alert share reaching each recall target."""
    order = np.argsort(-p, kind="stable")
    hits = np.cumsum(y[order]) / y.sum()
    out = []
    for t in targets:
        k = int(np.searchsorted(hits, t) + 1)
        out.append(
            {
                "recall_target": t,
                "alert_share": k / len(p),
                "alerts_per_1000": round(1000 * k / len(p), 1),
                "precision": float(y[order[:k]].mean()),
            }
        )
    return out


def calibration(y, p, bins=10) -> dict:
    """Reliability by score decile; scores come from class-balanced fits."""
    q = pd.qcut(pd.Series(p).rank(method="first"), bins, labels=False)
    table = (
        pd.DataFrame({"q": q, "y": y, "p": p})
        .groupby("q")
        .agg(mean_score=("p", "mean"), observed_rate=("y", "mean"), n=("y", "size"))
    )
    gap = (table.mean_score - table.observed_rate).abs()
    return {
        "mean_score": float(p.mean()),
        "observed_rate": float(y.mean()),
        "brier": float(brier_score_loss(y, p)),
        "brier_constant_rate": float(brier_score_loss(y, np.full(len(y), y.mean()))),
        "ece_deciles": float((gap * table.n).sum() / table.n.sum()),
        "deciles": table.round(4).reset_index().to_dict("records"),
    }


def subgroup(frame: pd.DataFrame, by: str, score: str) -> list[dict]:
    out = []
    for key, g in frame.groupby(by, observed=True):
        y = g.target.to_numpy()
        npos = int(y.sum())
        out.append(
            {
                by: str(key),
                "vehicles": len(g),
                "positives": npos,
                "rate": float(y.mean()),
                "ap": float(average_precision_score(y, g[score])) if 0 < npos < len(g) else None,
                "recall_top10_global": float(g.top10[g.target == 1].mean()) if npos else None,
                "alert_share_top10_global": float(g.top10.mean()),
                "descriptive_only": npos < SMALL,
            }
        )
    return out


def fold_thresholds(frame: pd.DataFrame, score: str, budgets=BUDGETS) -> dict:
    """Stability of the score threshold across the five fold models."""
    out = {}
    for b in budgets:
        per_fold = {int(f): float(np.quantile(g[score], 1 - b)) for f, g in frame.groupby("fold")}
        t = float(np.median(list(per_fold.values())))
        applied = {
            int(f): {
                "alert_share": float((g[score] >= t).mean()),
                "recall": float((g[score][g.target == 1] >= t).mean()),
            }
            for f, g in frame.groupby("fold")
        }
        out[str(b)] = {"per_fold": per_fold, "median": t, "median_applied_per_fold": applied}
    return out


def load(prep=PREP, run=RUN) -> pd.DataFrame:
    manifest = json.loads((prep / "manifest.json").read_text())
    for name in ("evaluation.parquet", "folds.csv"):
        if sha256(prep / name) != manifest["outputs_sha256"][name]:
            raise ValueError(f"{name} differs from the frozen preparation")
    summary = json.loads((run / "summary.json").read_text())
    if not summary["complete"]:
        raise ValueError("Consolidated run incomplete")
    oof = pd.read_parquet(run / "oof_predictions.parquet")
    ev = read_parquet(prep / "evaluation.parquet")
    frame = oof.merge(ev[["vehicle_id", "gap_to_repair", "repaired", "readouts"]], on="vehicle_id")
    if len(frame) != len(oof) or len(oof) != summary["evaluation"]["vehicles"]:
        raise ValueError("Predictions and evaluation set differ")
    reference = {f["file"]: f["sha256"] for f in json.loads(SOURCE_MANIFEST.read_text())["files"]}
    for name in ("train_tte.csv", "train_specifications.csv"):
        if sha256(RAW / name) != reference[name]:
            raise ValueError(f"{name} differs from the reference manifest")
    ids = set(frame.vehicle_id)
    # Development vehicles only: reserved rows are dropped as soon as the file is read.
    tte = read_csv(RAW / "train_tte.csv")
    tte = tte[tte.vehicle_id.isin(ids)].set_index("vehicle_id")
    specs = read_csv(RAW / "train_specifications.csv")
    specs = specs[specs.vehicle_id.isin(ids)].set_index("vehicle_id")
    frame["follow_up_left"] = (
        frame.vehicle_id.map(tte.length_of_study_time_step) - frame.time_step
    ).to_numpy()
    for c in specs.columns:
        frame[c] = frame.vehicle_id.map(specs[c]).fillna("__MISSING__")
    frame["is_v1"] = frame.vehicle_id.isin(
        set(read_parquet(V1 / "train.parquet", columns=["vehicle_id"]).vehicle_id)
    )
    frame["age_quartile"] = pd.qcut(frame.time_step, 4, labels=False)
    frame["readouts_quartile"] = pd.qcut(frame.readouts, 4, labels=False, duplicates="drop")
    return frame


def distance_profile(frame: pd.DataFrame, score: str) -> list[dict]:
    """Scores and top-5/10 % shares by distance to repair (repaired) or follow-up left."""
    groups = []
    rep = frame[frame.repaired == 1]
    cut = pd.cut(rep.gap_to_repair, GAP_BINS, right=True, include_lowest=True)
    for interval, g in rep.groupby(cut, observed=True):
        groups.append((f"repaired, gap {interval}", g))
    groups.append(("never repaired", frame[frame.repaired == 0]))
    return [
        {
            "group": name,
            "vehicles": len(g),
            "positives": int(g.target.sum()),
            "median_score": float(g[score].median()),
            "share_top5": float(g.top5.mean()),
            "share_top10": float(g.top10.mean()),
        }
        for name, g in groups
    ]


def errors(frame: pd.DataFrame, score: str) -> dict:
    fp = frame[frame.top5 & (frame.target == 0)]
    tn = frame[~frame.top5 & (frame.target == 0)]
    fn = frame[~frame.top20 & (frame.target == 1)]
    tp20 = frame[frame.top20 & (frame.target == 1)]
    later = fp[fp.repaired == 1]

    def describe(g):
        return {
            "n": len(g),
            "median_age": float(g.time_step.median()),
            "median_readouts": float(g.readouts.median()),
        }

    return {
        "false_positives_top5": {
            **describe(fp),
            "repaired_later": len(later),
            "repaired_later_gap": pd.cut(later.gap_to_repair, GAP_BINS)
            .value_counts(sort=False)
            .astype(int)
            .rename(str)
            .to_dict(),
            "never_repaired": int((fp.repaired == 0).sum()),
            "never_repaired_follow_up_left_median": float(
                fp[fp.repaired == 0].follow_up_left.median()
            ),
        },
        "true_negatives_outside_top5": {
            **describe(tn),
            "never_repaired_follow_up_left_median": float(
                tn[tn.repaired == 0].follow_up_left.median()
            ),
        },
        "false_negatives_outside_top20": {
            **describe(fn),
            "by_window_class": fn.window_class.value_counts()
            .sort_index()
            .astype(int)
            .rename(str)
            .to_dict(),
            "median_gap": float(fn.gap_to_repair.median()),
        },
        "true_positives_top20": {
            **describe(tp20),
            "median_gap": float(tp20.gap_to_repair.median()),
        },
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--out", type=Path, default=Path("reports/scania-finalization-analysis.json")
    )
    a = parser.parse_args(argv)
    if a.out.exists():
        raise FileExistsError(f"{a.out} exists; refusing to overwrite")
    frame = load()
    s = CANDIDATE
    p, y, w = frame[s].to_numpy(), frame.target.to_numpy(), frame.window_class.to_numpy()
    frame["top5"], frame["top10"], frame["top20"] = (top_mask(p, b) for b in (0.05, 0.10, 0.20))
    result = {
        "candidate": s,
        "source": str(RUN / "oof_predictions.parquet"),
        "vehicles": len(frame),
        "positives": int(y.sum()),
        "errors": errors(frame, s),
        "distance_profile": distance_profile(frame, s),
        "subgroups": {
            by: subgroup(frame, by, s)
            for by in ("age_quartile", "readouts_quartile", "is_v1", "fold")
            + tuple(c for c in frame.columns if c.startswith("Spec_"))
        },
        "budgets": {c: budget_table(y, frame[c].to_numpy(), w) for c in ("LR", "C1", "R")},
        "budget_for_recall": {
            c: budget_for_recall(y, frame[c].to_numpy()) for c in ("LR", "C1", "R")
        },
        "fold_thresholds": fold_thresholds(frame, s),
        "calibration": {c: calibration(y, frame[c].to_numpy()) for c in ("LR", "C1", "R")},
        "official_validation_read": False,
        "official_test_read": False,
        "holdout_read": False,
        "fits": 0,
    }
    a.out.write_text(json.dumps(result, indent=2, default=float), newline="\n")
    print(json.dumps({k: result[k] for k in ("errors", "budget_for_recall")}, indent=1))


if __name__ == "__main__":
    main()
