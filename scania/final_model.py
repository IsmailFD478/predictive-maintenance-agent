"""Single final training of the frozen C1 candidate on the allowed development vehicles.

Same configuration, examples (L0 instants of the 19,840 allowed vehicles), explicit weights
and features as the consolidated comparison (docs/SCANIA_GEL_EVALUATION_FINALE.md). One fit,
in a child process supervised for memory (1.5 GB reserve, 6 GB ceiling). Saves the model with
its parameters, library versions, fingerprints and provenance in artifacts/scania-final-c1/;
registers nothing in MLflow, sets no alias and does not replace the deployed model.

    python -m scania.final_model run
"""

from __future__ import annotations

import os

os.environ["OMP_NUM_THREADS"] = "2"
os.environ["OPENBLAS_NUM_THREADS"] = "2"
os.environ["MKL_NUM_THREADS"] = "2"
os.environ.setdefault("ARROW_DEFAULT_MEMORY_POOL", "system")
import argparse
import hashlib
import json
import platform
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

from scania import consolidated_eval as ce
from scania import final_config as fc
from scania.construction import sha256


def columns_sha(cols) -> str:
    return hashlib.sha256("\n".join(cols).encode()).hexdigest()


def versions() -> dict:
    import joblib
    import pyarrow
    import scipy
    import sklearn

    return {
        "python": platform.python_version(),
        "scikit-learn": sklearn.__version__,
        "numpy": np.__version__,
        "pandas": pd.__version__,
        "scipy": scipy.__version__,
        "pyarrow": pyarrow.__version__,
        "joblib": joblib.__version__,
    }


def save(model, cols, out: Path, provenance: dict) -> dict:
    """model.joblib (pipeline, columns, threshold) + metadata.json with its fingerprint."""
    import joblib

    out.mkdir(parents=True, exist_ok=False)
    bundle = {
        "model": model,
        "columns": list(cols),
        "threshold": fc.THRESHOLD,
        "candidate": fc.CANDIDATE,
        "task": "repair_within_48_steps_risk_score",
        "output": "risk score (not a calibrated probability)",
        "status": "FINAL_CANDIDATE_NOT_REGISTERED",
    }
    tmp = out / "model.tmp.joblib"
    joblib.dump(bundle, tmp)
    tmp.replace(out / "model.joblib")
    est = model.steps[-1][1]
    meta = {
        **provenance,
        "candidate": fc.CANDIDATE,
        "pipeline": repr(model),
        "estimator_params": {k: repr(v) for k, v in sorted(est.get_params().items())},
        "n_iter": int(est.n_iter_),
        "columns": len(cols),
        "columns_sha256": columns_sha(cols),
        "threshold": fc.THRESHOLD,
        "alert_budget_dev": fc.ALERT_BUDGET_DEV,
        "output": "risk score, no calibration",
        "versions": versions(),
        "model_sha256": sha256(out / "model.joblib"),
        "registered": False,
        "alias": None,
        "deployed": False,
    }
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), newline="\n")
    return meta


def training_rows(prep: Path = fc.PREP):
    """L0 included instants of every allowed vehicle and their row indices in features."""
    import pyarrow.parquet as pq

    inst = pd.read_parquet(prep / "instants.parquet")
    inst = inst[inst.included].sort_values(["vehicle_id", "pos"]).reset_index(drop=True)
    keys = pq.read_table(prep / "features.parquet", columns=["vehicle_id", "pos"]).to_pandas()
    rows = pd.MultiIndex.from_frame(keys).get_indexer(
        pd.MultiIndex.from_frame(inst[["vehicle_id", "pos"]])
    )
    if (rows < 0).any():
        raise ValueError("Missing features")
    return inst, rows


def check_inputs(prep: Path = fc.PREP) -> dict:
    manifest = json.loads((prep / "manifest.json").read_text())
    for name, digest in manifest["outputs_sha256"].items():
        if sha256(prep / name) != digest:
            raise ValueError(f"{name} differs from the frozen preparation")
    from scania.holdout_v1 import check_sources, git_state

    git = git_state()
    if git["dirty"]:
        raise PermissionError("Working tree not clean; commit the frozen code first")
    return {
        "git": git,
        "preparation_manifest_sha256": sha256(prep / "manifest.json"),
        "preparation_outputs_sha256": manifest["outputs_sha256"],
        "sources_sha256": check_sources(("train_operational_readouts.csv", "train_tte.csv")),
        "freeze_document_sha256": sha256(fc.FREEZE_DOC),
        "finalization_report_sha256": sha256(fc.FINALIZATION_REPORT),
    }


def fit_child(prep: Path, out: Path) -> None:
    import joblib

    from scania.consolidated_run import load_rows
    from scania.early_stopping import REFERENCE

    provenance = check_inputs(prep)
    cols = list(joblib.load(REFERENCE)["columns"])
    inst, rows = training_rows(prep)
    X = load_rows(prep / "features.parquet", cols, rows)
    y = inst.target.astype(int).to_numpy()
    start = time.perf_counter()
    model = ce.fit(fc.CANDIDATE, X, y, inst.weight.to_numpy(), fc.SEED)
    seconds = round(time.perf_counter() - start, 1)
    provenance.update(
        {
            "training": {
                "vehicles": int(inst.vehicle_id.nunique()),
                "examples": len(inst),
                "positives": int(y.sum()),
                "rule": "L0 instants, vehicle weight 1/included, x n/(2 n_c) raw counts",
                "fit_seconds": seconds,
            },
            "command": " ".join(sys.argv),
        }
    )
    save(model, cols, out, provenance)


def run(prep: Path = fc.PREP, out: Path = fc.MODEL_DIR) -> dict:
    from scania.consolidated_run import supervise

    if out.exists():
        raise FileExistsError(f"{out} exists; refusing to overwrite")
    res = supervise(
        [sys.executable, "-m", "scania.final_model", "fit", "--prep", str(prep), "--out", str(out)]
    )
    if res["returncode"] != 0 or res["breach"]:
        raise SystemExit(f"Final training stopped: {res}")
    meta = json.loads((out / "metadata.json").read_text())
    meta["supervisor"] = res
    (out / "metadata.json").write_text(json.dumps(meta, indent=2), newline="\n")
    print(json.dumps({k: meta[k] for k in ("training", "n_iter", "model_sha256", "supervisor")}))
    return meta


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    for name in ("run", "fit"):
        s = sub.add_parser(name)
        s.add_argument("--prep", type=Path, default=fc.PREP)
        s.add_argument("--out", type=Path, default=fc.MODEL_DIR)
    a = parser.parse_args(argv)
    if a.cmd == "fit":
        from threadpoolctl import threadpool_limits

        with threadpool_limits(2):
            fit_child(a.prep, a.out)
    else:
        run(a.prep, a.out)


if __name__ == "__main__":
    main()
