"""Supervised, resumable execution of the consolidated comparison (amendment, section 11).

Same question, configurations, examples, folds, weights and comparisons as
docs/SCANIA_PROTOCOLE_CONSOLIDE.md; only the execution changes:

- order C1 (5 folds) -> C1 determinism check -> R (5 folds) -> LR (5 folds);
- each fit runs in its own process (`fit` sub-command) and saves its predictions at once;
  a rerun skips finished fits (resume);
- the supervisor (`run`) samples the memory of the child process tree and of the machine
  every 0.2 s, kills the child if fewer than 1.5 GB remain available (or above 6 GB), and
  records its measurements after every fit and on stop;
- LR uses in-place imputation and standardisation (`low_copy`), same solver, precision and
  parameters; features are loaded only for the rows a fit needs.

`summarize` computes the pre-registered metrics; if a configuration is missing, the summary
is marked incomplete and no selection is made. Never reads the official validation, the
official test or the v2 holdout; saves and registers no model.
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "2"
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
import argparse
import contextlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
import psutil

from scania import consolidated_eval as ce
from scania.construction import sha256

ORDER = (
    [("C1", f, ce.SEED) for f in range(ce.FOLDS)]
    + [("C1", 0, ce.CHECK_SEED)]
    + [("R", f, ce.SEED) for f in range(ce.FOLDS)]
    + [("LR", f, ce.SEED) for f in range(ce.FOLDS)]
)
PERIOD = 0.2


def job_name(config, fold, seed):
    return f"{config}_fold{fold}_seed{seed}"


def load_rows(path: Path, cols: list, rows: np.ndarray, batch=10000) -> np.ndarray:
    """float64 matrix of the requested parquet rows (in the requested order), batch by batch."""
    import pyarrow.parquet as pq

    pf = pq.ParquetFile(path)
    if sorted(pf.schema_arrow.names[3:]) != cols:
        raise ValueError("Feature columns differ from the v1 schema")
    rows = np.asarray(rows)
    out = np.empty((len(rows), len(cols)), dtype=np.float64)
    filled = np.zeros(len(rows), bool)
    offset = 0
    for b in pf.iter_batches(batch_size=batch, columns=cols):
        n = b.num_rows
        sel = np.flatnonzero((rows >= offset) & (rows < offset + n))
        if len(sel):
            part = np.column_stack([b.column(c).to_numpy(zero_copy_only=False) for c in cols])
            out[sel] = part[rows[sel] - offset]
            filled[sel] = True
        offset += n
    if not filled.all():
        raise ValueError("Requested rows missing from the feature file")
    return out


def plan_rows(prep: Path, fold: int):
    """Row indices (training rows of the other folds, evaluation rows of this fold)."""
    import pyarrow.parquet as pq

    keys = pq.read_table(prep / "features.parquet", columns=["vehicle_id", "pos"]).to_pandas()
    index = pd.MultiIndex.from_frame(keys)
    folds = pd.read_csv(prep / "folds.csv").set_index("vehicle_id").fold
    inst = pd.read_parquet(prep / "instants.parquet")
    inst = inst[inst.included].sort_values(["vehicle_id", "pos"]).reset_index(drop=True)
    ev = pd.read_parquet(prep / "evaluation.parquet").sort_values("vehicle_id")
    ev = ev.reset_index(drop=True)
    learn = inst[inst.vehicle_id.map(folds).to_numpy() != fold]
    held = ev[ev.vehicle_id.map(folds).to_numpy() == fold]
    if set(learn.vehicle_id) & set(held.vehicle_id):
        raise ValueError("Evaluated vehicle in its own training set")
    tr = index.get_indexer(pd.MultiIndex.from_frame(learn[["vehicle_id", "pos"]]))
    te = index.get_indexer(pd.MultiIndex.from_frame(held[["vehicle_id", "pos"]]))
    if (tr < 0).any() or (te < 0).any():
        raise ValueError("Missing features")
    return learn, held, tr, te


def fit_job(prep: Path, out: Path, config: str, fold: int, seed: int):
    """One fit in this process; writes <job>.npz and <job>.json atomically."""
    import joblib

    from scania.early_stopping import REFERENCE

    cols = list(joblib.load(REFERENCE)["columns"])
    learn, held, tr, te = plan_rows(prep, fold)
    X = load_rows(prep / "features.parquet", cols, tr)
    start = time.perf_counter()
    m = ce.fit(
        config,
        X,
        learn.target.astype(int).to_numpy(),
        learn.weight.to_numpy(),
        seed,
        low_copy=config == "LR",
    )
    del X
    p = m.predict_proba(load_rows(prep / "features.parquet", cols, te))[:, 1]
    est = m.steps[-1][1]
    name = job_name(config, fold, seed)
    meta = {
        "config": config,
        "fold": fold,
        "seed": seed,
        "train_examples": len(learn),
        "train_vehicles": int(learn.vehicle_id.nunique()),
        "eval_vehicles": len(held),
        "fit_seconds": round(time.perf_counter() - start, 1),
        "n_iter": int(np.max(est.n_iter_)),
        "low_copy": config == "LR",
    }
    tmp = out / f"{name}.tmp.npz"
    np.savez(tmp, vehicle_id=held.vehicle_id.to_numpy(), p=p)
    tmp.replace(out / f"{name}.npz")
    (out / f"{name}.json").write_text(json.dumps(meta, indent=2), newline="\n")


def tree_rss_mb(proc: psutil.Process) -> float:
    total = 0
    for p in [proc, *proc.children(recursive=True)]:
        with contextlib.suppress(psutil.NoSuchProcess):
            total += p.memory_info().rss
    return total / 2**20


def kill_tree(proc: psutil.Process):
    for p in [*proc.children(recursive=True), proc]:
        with contextlib.suppress(psutil.NoSuchProcess):
            p.kill()


def supervise(cmd, period=PERIOD):
    """Run cmd, sampling child-tree RSS and machine availability; kill on breach."""
    start = time.perf_counter()
    child = subprocess.Popen(cmd)
    proc = psutil.Process(child.pid)
    peak, low, breach = 0.0, float("inf"), None
    while child.poll() is None:
        try:
            rss = tree_rss_mb(proc)
        except psutil.NoSuchProcess:
            break
        available = psutil.virtual_memory().available / 2**20
        peak, low = max(peak, rss), min(low, available)
        if rss > ce.MEMORY_LIMIT_MB or available < ce.MIN_AVAILABLE_MB:
            breach = {"rss_mb": round(rss), "available_mb": round(available)}
            kill_tree(proc)
            break
        time.sleep(period)
    child.wait()
    return {
        "returncode": child.returncode,
        "seconds": round(time.perf_counter() - start, 1),
        "peak_tree_rss_mb": round(peak),
        "min_available_mb": round(low),
        "breach": breach,
    }


def run(prep: Path, out: Path):
    manifest = json.loads((prep / "manifest.json").read_text())
    for name, digest in manifest["outputs_sha256"].items():
        if sha256(prep / name) != digest:
            raise ValueError(f"{name} differs from the frozen preparation")
    if (out / "summary.json").exists():
        raise FileExistsError(f"{out} already summarized; refusing to overwrite")
    out.mkdir(parents=True, exist_ok=True)
    log_path = out / "supervisor.json"
    log = json.loads(log_path.read_text()) if log_path.exists() else {"jobs": []}
    log["start_available_mb"] = round(psutil.virtual_memory().available / 2**20)
    for config, fold, seed in ORDER:
        name = job_name(config, fold, seed)
        if (out / f"{name}.npz").exists():
            continue
        available = psutil.virtual_memory().available / 2**20
        if available < ce.MIN_AVAILABLE_MB:
            log["stopped"] = {"before": name, "available_mb": round(available)}
            break
        cmd = [
            sys.executable,
            "-m",
            "scania.consolidated_run",
            "fit",
            "--prep",
            str(prep),
            "--out",
            str(out),
            "--config",
            config,
            "--fold",
            str(fold),
            "--seed",
            str(seed),
        ]
        res = supervise(cmd)
        log["jobs"].append({"job": name, "available_before_mb": round(available), **res})
        log_path.write_text(json.dumps(log, indent=2), newline="\n")
        print(name, res, flush=True)
        if res["breach"] or res["returncode"] != 0:
            log["stopped"] = {"during": name, **res}
            break
    log_path.write_text(json.dumps(log, indent=2), newline="\n")
    return log


def load_predictions(prep: Path, out: Path):
    ev = pd.read_parquet(prep / "evaluation.parquet").sort_values("vehicle_id")
    ev = ev.reset_index(drop=True)
    folds = pd.read_csv(prep / "folds.csv").set_index("vehicle_id").fold
    ev["fold"] = ev.vehicle_id.map(folds).astype(int)
    preds, missing = {}, []
    for config in ce.CONFIGS:
        p = pd.Series(np.nan, index=ev.vehicle_id)
        for f in range(ce.FOLDS):
            path = out / f"{job_name(config, f, ce.SEED)}.npz"
            if not path.exists():
                missing.append(job_name(config, f, ce.SEED))
                continue
            d = np.load(path)
            p.loc[d["vehicle_id"]] = d["p"]
        if not p.isna().any():
            preds[config] = p.to_numpy()
    return ev, preds, missing


def summarize(prep: Path, out: Path, uri: str):
    from scania.diagnose import V1, read_parquet

    ev, preds, missing = load_predictions(prep, out)
    ev["is_v1"] = ev.vehicle_id.isin(
        set(read_parquet(V1 / "train.parquet", columns=["vehicle_id"]).vehicle_id)
    )
    ev["age_quartile"] = pd.qcut(ev.time_step, 4, labels=False)
    y = ev.target.to_numpy()
    complete = not missing
    per_config = {c: ce.metrics(ev, p) for c, p in preds.items()}
    errs = {c: ce.errors(ev, p) for c, p in preds.items()}
    comparisons = {}
    if {"C1", "R"} <= set(preds):
        comparisons["R_minus_C1"] = ce.paired_bootstrap(y, preds["C1"], preds["R"])
    if {"C1", "LR"} <= set(preds):
        comparisons["C1_minus_LR"] = ce.paired_bootstrap(y, preds["LR"], preds["C1"])
        comparisons["R_minus_LR_descriptive"] = ce.paired_bootstrap(y, preds["LR"], preds["R"])
    check = out / job_name("C1", 0, ce.CHECK_SEED)
    determinism = None
    if check.with_suffix(".npz").exists() and "C1" in preds:
        d = np.load(check.with_suffix(".npz"))
        ref = pd.Series(preds["C1"], index=ev.vehicle_id).loc[d["vehicle_id"]].to_numpy()
        determinism = float(np.max(np.abs(d["p"] - ref)))
    metas = [json.loads(p.read_text()) for p in sorted(out.glob("*_seed*.json"))]
    lr_iter = [m["n_iter"] for m in metas if m["config"] == "LR"]
    supervisor = json.loads((out / "supervisor.json").read_text())
    summary = {
        "protocol": "docs/SCANIA_PROTOCOLE_CONSOLIDE.md (sections 3-5, 8, 11)",
        "git_commit": subprocess.run(
            ["git", "rev-parse", "HEAD"], capture_output=True, text=True
        ).stdout.strip(),
        "complete": complete,
        "missing_fits": missing,
        "evaluation": {"vehicles": len(ev), "positives": int(y.sum()), "rate": float(y.mean())},
        "per_config": per_config,
        "error_analysis": {
            c: {k: v for k, v in e.items() if k != "top5_vehicle_ids"} for c, e in errs.items()
        },
        "top5_overlap_share": {
            f"{a}_{b}": len(set(errs[a]["top5_vehicle_ids"]) & set(errs[b]["top5_vehicle_ids"]))
            / len(errs[a]["top5_vehicle_ids"])
            for a, b in (("LR", "C1"), ("C1", "R"), ("LR", "R"))
            if a in errs and b in errs
        },
        "comparisons": comparisons,
        "selection": ce.select(comparisons)
        if complete
        else {
            "experimental_reference": None,
            "notes": ["incomplete: no selection"],
            "promoted_or_registered": False,
        },
        "c1_determinism_max_abs_diff_fold0": determinism,
        "lr_convergence": {
            "n_iter": lr_iter,
            "max_iter": 1000,
            "converged_all": bool(lr_iter) and all(i < 1000 for i in lr_iter),
        },
        "fits": metas,
        "supervisor": supervisor,
        "official_validation_read": False,
        "official_test_read": False,
        "holdout_read": False,
        "models_saved": False,
    }
    frame = ev[["vehicle_id", "fold", "time_step", "target", "window_class"]].copy()
    for c, p in preds.items():
        frame[c] = p
    frame.to_parquet(out / "oof_predictions.parquet", index=False)
    (out / "summary.json").write_text(json.dumps(summary, indent=2), newline="\n")
    import mlflow

    mlflow.set_tracking_uri(uri)
    mlflow.set_experiment(ce.EXPERIMENT)
    for c in preds:
        with mlflow.start_run(run_name=c):
            mlflow.log_params(
                {
                    "config": c,
                    "git_commit": summary["git_commit"],
                    "complete_comparison": complete,
                    "status": "RESEARCH_ONLY",
                    "model_saved": False,
                }
            )
            mlflow.log_metrics({"ap": per_config[c]["ap"], "roc_auc": per_config[c]["roc_auc"]})
    print(
        json.dumps(
            {
                k: summary[k]
                for k in (
                    "complete",
                    "missing_fits",
                    "comparisons",
                    "selection",
                    "lr_convergence",
                    "c1_determinism_max_abs_diff_fold0",
                )
            },
            indent=1,
        )
    )
    return summary


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("fit", "run", "summarize"):
        s = sub.add_parser(name)
        s.add_argument("--prep", type=Path, default=ce.PREP)
        s.add_argument("--out", type=Path, default=Path("artifacts/scania-dev-consolidated-run2"))
        if name == "fit":
            s.add_argument("--config", choices=ce.CONFIGS, required=True)
            s.add_argument("--fold", type=int, required=True)
            s.add_argument("--seed", type=int, default=ce.SEED)
        if name == "summarize":
            s.add_argument("--uri", default="sqlite:///scania-mlflow.db")
    a = parser.parse_args(argv)
    if a.cmd == "fit":
        from threadpoolctl import threadpool_limits

        with threadpool_limits(2):
            fit_job(a.prep, a.out, a.config, a.fold, a.seed)
    elif a.cmd == "run":
        run(a.prep, a.out)
    else:
        summarize(a.prep, a.out, a.uri)


if __name__ == "__main__":
    main()
