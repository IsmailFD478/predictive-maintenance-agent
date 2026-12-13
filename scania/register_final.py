"""Register the existing final C1 model in the local (Windows) MLflow registry.

No training, no prediction, no holdout access: the exact `artifacts/scania-final-c1/model.joblib`
is logged as-is (SHA-256 checked against its metadata and the DVC lock), verified again after
download from the registry, and registered as `scania-risk48-c1-final` with RESEARCH_ONLY tags,
the frozen threshold and the "uncalibrated risk score" mention. The holdout metrics are copied
from the existing report `reports/scania-final-evaluation.json` (never recomputed). No alias,
no stage, no selection file written; V1/V2 registered models are left untouched.

Idempotent: a verified version with the same model fingerprint is reused; any other version
under this name makes the command refuse.

    python -m scania.register_final check
    python -m scania.register_final register
"""

from __future__ import annotations

import os

os.environ["MLFLOW_DISABLE_TELEMETRY"] = "true"
os.environ["DO_NOT_TRACK"] = "1"
os.environ["MLFLOW_DISABLE_AGENT_HINT"] = "1"
import argparse
import json
import tempfile
from pathlib import Path

from scania import final_config as fc
from scania.import_model import check_bundle, download, dvc_check, git_commit, sha256

NAME = "scania-risk48-c1-final"
EXPERIMENT = "scania-risk48-c1-final-registration"
URI = "sqlite:///scania-mlflow.db"
DVC_LOCK = Path("pipelines/scania-final/dvc.lock")
ARTIFACT = "model/model.joblib"
PROVENANCE_FILES = (
    fc.MODEL_DIR / "metadata.json",
    fc.FINAL_REPORT,
    Path("reports/scania-holdout-v1-manifest.json"),
    fc.DEV_CHECK,
)


def copied_metrics(report: dict) -> dict:
    """Holdout metrics copied from the final report (no recomputation)."""
    m = report["metrics"]
    t = m["threshold"]
    tp = round(t["recall"] * m["positives"])
    if abs(tp / t["alerts"] - t["precision"]) > 1e-12:
        raise ValueError("Report counts are inconsistent")
    return {
        "holdout_vehicles": m["vehicles"],
        "holdout_positives": m["positives"],
        "holdout_ap": m["ap"],
        "holdout_ap_ci95_low": m["ap_bootstrap"]["ci"][0],
        "holdout_ap_ci95_high": m["ap_bootstrap"]["ci"][1],
        "holdout_roc_auc": m["roc_auc"],
        "holdout_alert_share": t["alert_share"],
        "holdout_alerts": t["alerts"],
        "holdout_precision": t["precision"],
        "holdout_recall": t["recall"],
        # Confusion counts derived arithmetically from the report's own counts.
        "holdout_tp": tp,
        "holdout_fp": t["alerts"] - tp,
        "holdout_fn": m["positives"] - tp,
        "holdout_tn": m["vehicles"] - t["alerts"] - (m["positives"] - tp),
    }


def provenance(model_dir: Path = fc.MODEL_DIR, dvc_lock: Path | None = DVC_LOCK) -> dict:
    """Read-only checks of the saved final model; raises on any inconsistency."""
    meta = json.loads((model_dir / "metadata.json").read_text())
    digest = sha256(model_dir / "model.joblib")
    if digest != meta["model_sha256"]:
        raise ValueError("model.joblib differs from its metadata fingerprint")
    if meta["registered"] or meta["alias"] is not None or meta["deployed"]:
        raise ValueError("Metadata do not describe an unregistered final candidate")
    if meta["threshold"] != fc.THRESHOLD or meta["candidate"] != fc.CANDIDATE:
        raise ValueError("Metadata differ from the frozen settings")
    bundle = check_bundle(model_dir / "model.joblib")  # loaded, never used to predict
    if bundle["threshold"] != fc.THRESHOLD or len(bundle["columns"]) != meta["columns"]:
        raise ValueError("Bundle differs from its metadata")
    report = json.loads(fc.FINAL_REPORT.read_text())
    if report["model_sha256"] != digest:
        raise ValueError("Final report was not produced by this model")
    prov = {
        "model_sha256": digest,
        "model_bytes": str((model_dir / "model.joblib").stat().st_size),
        "candidate": fc.CANDIDATE,
        "threshold": repr(fc.THRESHOLD),
        "alert_budget_dev": repr(fc.ALERT_BUDGET_DEV),
        "threshold_basis": "median over fold models of the 0.90 quantile of OOF C1 scores "
        "(10 % alert budget on development data; demonstration convention)",
        "output": "uncalibrated risk score (not a probability)",
        "status": "RESEARCH_ONLY",
        "n_columns": str(meta["columns"]),
        "columns_sha256": meta["columns_sha256"],
        "trained_at_commit": meta["git"]["commit"],
        "registered_at_commit": git_commit(),
        "sklearn": meta["versions"]["scikit-learn"],
        "training_examples": str(meta["training"]["examples"]),
        "training_vehicles": str(meta["training"]["vehicles"]),
        "final_report_sha256": sha256(fc.FINAL_REPORT),
        "metrics_source": "copied from reports/scania-final-evaluation.json, not recomputed",
        "holdout_consulted": "true (single final evaluation, 13/12/2026)",
        "import_kind": "copy_of_existing_model_no_retraining",
    }
    if dvc_lock is not None:
        prov.update(dvc_check(dvc_lock, model_dir.as_posix(), model_dir))
    return {"tags": prov, "metrics": copied_metrics(report)}


def _versions(client):
    return list(client.search_model_versions(f"name='{NAME}'"))


def register(prov: dict, uri: str = URI, model_dir: Path = fc.MODEL_DIR) -> dict:
    from mlflow import MlflowClient
    from mlflow.exceptions import MlflowException

    client = MlflowClient(tracking_uri=uri)
    digest = prov["tags"]["model_sha256"]
    versions = _versions(client)
    others = [v for v in versions if v.tags.get("model_sha256") != digest]
    if others:
        raise ValueError(f"{NAME} already holds another model; refusing")
    version = versions[0] if versions else None
    if len(versions) > 1:
        raise ValueError(f"{NAME} holds duplicate versions; refusing")
    reused = version is not None
    if version is None:
        experiment = client.get_experiment_by_name(EXPERIMENT)
        exp_id = experiment.experiment_id if experiment else client.create_experiment(EXPERIMENT)
        run = client.create_run(exp_id, run_name="register-c1-final", tags=prov["tags"])
        rid = run.info.run_id
        client.log_artifact(rid, str(model_dir / "model.joblib"), artifact_path="model")
        for f in PROVENANCE_FILES:
            client.log_artifact(rid, str(f), artifact_path="provenance")
        for k, v in prov["metrics"].items():
            client.log_metric(rid, k, float(v))
        client.set_terminated(rid)
        try:
            client.get_registered_model(NAME)
        except MlflowException:
            client.create_registered_model(
                NAME,
                tags={"status": "RESEARCH_ONLY", "output": prov["tags"]["output"]},
                description="Final C1 candidate (RESEARCH_ONLY). Uncalibrated risk score; "
                f"frozen threshold {prov['tags']['threshold']}. Holdout metrics copied from "
                "reports/scania-final-evaluation.json. Not deployed; no alias.",
            )
        version = client.create_model_version(
            NAME, source=f"runs:/{rid}/model", run_id=rid, tags=prov["tags"]
        )
    number = str(version.version)
    with tempfile.TemporaryDirectory() as tmp:
        copy = download(uri, version.run_id, ARTIFACT, tmp)
        ok = sha256(copy) == digest
    client.set_model_version_tag(NAME, number, "registry_artifact_verified", str(ok).lower())
    if not ok:
        raise ValueError("Downloaded artifact differs from the final model")
    aliases = client.get_registered_model(NAME).aliases
    if aliases:
        raise ValueError(f"Unexpected aliases on {NAME}: {aliases}")
    return {
        "name": NAME,
        "version": number,
        "run_id": version.run_id,
        "artifact_path": ARTIFACT,
        "model_sha256": digest,
        "downloaded_sha256_matches": ok,
        "reused_existing_version": reused,
        "aliases": {},
    }


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("step", choices=["check", "register"])
    parser.add_argument("--uri", default=URI)
    a = parser.parse_args(argv)
    prov = provenance()
    if a.step == "check":
        print(json.dumps(prov, indent=2))
    else:
        print(json.dumps(register(prov, a.uri), indent=2))


if __name__ == "__main__":
    main()
