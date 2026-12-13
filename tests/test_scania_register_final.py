import json
from pathlib import Path

import numpy as np
import pytest

from scania import consolidated_eval as ce
from scania import final_config as fc
from scania import final_model as fm
from scania import register_final as rf
from scania.import_model import sha256

REPORT = {
    "metrics": {
        "vehicles": 100,
        "positives": 10,
        "ap": 0.3,
        "ap_bootstrap": {"ci": [0.2, 0.4]},
        "roc_auc": 0.8,
        "threshold": {"alerts": 12, "alert_share": 0.12, "precision": 0.5, "recall": 0.6},
    }
}


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    rng = np.random.default_rng(0)
    X = rng.normal(size=(300, 4))
    y = (X[:, 0] + rng.normal(size=300) > 1.2).astype(int)
    model = ce.fit("C1", X, y, np.ones(300), fc.SEED)
    fm.save(
        model,
        [f"c{i}" for i in range(4)],
        fc.MODEL_DIR,
        {"git": {"commit": "abc", "dirty": False}, "training": {"examples": 300, "vehicles": 30}},
    )
    Path("reports").mkdir()
    report = {**REPORT, "model_sha256": sha256(fc.MODEL_DIR / "model.joblib")}
    fc.FINAL_REPORT.write_text(json.dumps(report))
    Path("reports/scania-holdout-v1-manifest.json").write_text("{}")
    fc.DEV_CHECK.write_text("{}")
    return tmp_path


def test_copied_metrics_and_derived_confusion():
    m = rf.copied_metrics(REPORT)
    assert m["holdout_ap"] == 0.3 and m["holdout_ap_ci95_high"] == 0.4
    assert (m["holdout_tp"], m["holdout_fp"], m["holdout_fn"], m["holdout_tn"]) == (6, 6, 4, 84)
    assert sum(m[k] for k in ("holdout_tp", "holdout_fp", "holdout_fn", "holdout_tn")) == 100


def test_provenance_refuses_tampered_model(workspace):
    with open(fc.MODEL_DIR / "model.joblib", "ab") as f:
        f.write(b"x")
    with pytest.raises(ValueError, match="fingerprint"):
        rf.provenance(dvc_lock=None)


def test_register_is_exact_idempotent_and_without_alias(workspace):
    from mlflow import MlflowClient

    uri = f"sqlite:///{workspace.as_posix()}/reg.db"
    prov = rf.provenance(dvc_lock=None)
    assert prov["tags"]["status"] == "RESEARCH_ONLY"
    assert prov["tags"]["threshold"] == repr(fc.THRESHOLD)
    assert "uncalibrated" in prov["tags"]["output"]
    assert all(isinstance(v, str) for v in prov["tags"].values())
    first = rf.register(prov, uri)
    assert first["downloaded_sha256_matches"] and not first["reused_existing_version"]
    client = MlflowClient(tracking_uri=uri)
    run = client.get_run(first["run_id"])
    assert run.data.metrics["holdout_ap"] == 0.3
    assert run.data.tags["metrics_source"].startswith("copied from")
    again = rf.register(prov, uri)
    assert again["reused_existing_version"] and again["version"] == first["version"]
    assert len(client.search_model_versions(f"name='{rf.NAME}'")) == 1
    assert len(client.search_runs([run.info.experiment_id])) == 1
    assert client.get_registered_model(rf.NAME).aliases == {}
    v = client.get_model_version(rf.NAME, first["version"])
    assert v.tags["registry_artifact_verified"] == "true"


def test_register_refuses_another_model_under_the_name(workspace):
    from mlflow import MlflowClient

    uri = f"sqlite:///{workspace.as_posix()}/reg.db"
    client = MlflowClient(tracking_uri=uri)
    client.create_registered_model(rf.NAME)
    client.create_model_version(rf.NAME, source="x", tags={"model_sha256": "other"})
    with pytest.raises(ValueError, match="another model"):
        rf.register(rf.provenance(dvc_lock=None), uri)
