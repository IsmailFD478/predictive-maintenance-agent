"""C1 integration in the API: verified loading by selection, rollback, response fields,
separate rights, and consistency with direct predictions on development vehicles only."""

import hashlib
import json
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyClassifier

from scania.api import SCORE_TYPE, ModelLoadError, create_app, load_selected
from scania.data import features

C1_THRESHOLD = 0.657407128264385
HIST = pd.DataFrame({"time_step": [1.0, 2.0], "anon": [1.0, 2.0]})
REQ = {
    "vehicle_id": 1,
    "observations": [
        {"time_step": 1, "values": {"anon": 1}},
        {"time_step": 2, "values": {"anon": 2}},
    ],
}


def bundle(threshold, rate=0.7):
    """Constant score `rate` (prior of the fitted labels)."""
    cols = list(features(HIST))
    y = [1] * int(rate * 10) + [0] * (10 - int(rate * 10))
    model = DummyClassifier(strategy="prior").fit(pd.DataFrame([features(HIST)] * 10), y)
    return {"model": model, "columns": cols, "threshold": threshold}


def register(uri, name, b, tmp_path):
    from mlflow import MlflowClient

    path = tmp_path / f"{name}.joblib"
    joblib.dump(b, path)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    client = MlflowClient(tracking_uri=uri)
    exp = client.get_experiment_by_name("t") or None
    exp_id = exp.experiment_id if exp else client.create_experiment("t")
    run = client.create_run(exp_id)
    client.log_artifact(run.info.run_id, str(path), artifact_path="model")
    client.create_registered_model(name)
    client.create_model_version(
        name, f"runs:/{run.info.run_id}/model", run.info.run_id, tags={"model_sha256": digest}
    )
    return {
        "name": name,
        "version": "1",
        "run_id": run.info.run_id,
        "artifact_path": f"model/{path.name}",
        "tracking_uri": uri,
        "status": "RESEARCH_ONLY",
        "alias": None,
        "model_sha256": digest,
        "threshold": b["threshold"],
        "n_columns": len(b["columns"]),
    }


@pytest.fixture
def registry(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    uri = f"sqlite:///{tmp_path.as_posix()}/reg.db"
    c1 = register(uri, "scania-risk48-c1-final", bundle(C1_THRESHOLD), tmp_path)
    v1 = register(uri, "scania-risk48", bundle(0.93), tmp_path)
    v1.pop("model_sha256")  # the Windows V1 selection carries no SHA-256
    v1.pop("threshold")
    v1.pop("n_columns")
    return {"c1": c1, "v1": v1, "tmp": tmp_path}


def client_for(selection, tmp_path, monkeypatch, name="selection.json"):
    path = tmp_path / name
    path.write_text(json.dumps(selection))
    monkeypatch.setenv("SCANIA_SELECTION", str(path))
    monkeypatch.delenv("MLFLOW_TRACKING_URI", raising=False)
    return TestClient(create_app(db_path=tmp_path / "orders.db"))


def test_c1_selection_loads_verified_and_exposes_risk_score(registry, monkeypatch):
    with client_for(registry["c1"], registry["tmp"], monkeypatch) as c:
        h = c.get("/health").json()
        assert h["model_name"] == "scania-risk48-c1-final" and h["model_version"] == "1"
        assert h["sha256_verified"] is True and h["model_sha256"] == registry["c1"]["model_sha256"]
        assert h["threshold"] == C1_THRESHOLD and h["score_type"] == SCORE_TYPE
        p = c.post("/predict", json=REQ).json()
    assert p["risk_score"] == pytest.approx(0.7)
    assert p["threshold"] == C1_THRESHOLD and p["alert"] is True
    assert p["score_type"] == "RISK_SCORE_NOT_PROBABILITY" and p["status"] == "RESEARCH_ONLY"
    assert p["model_name"] == "scania-risk48-c1-final" and p["model_version"] == "1"
    assert not any("probab" in k for k in p)


@pytest.mark.parametrize(
    "change",
    [
        {"model_sha256": "0" * 64},
        {"model_sha256": ""},
        {"run_id": "0" * 32},
        {"version": "2"},
        {"name": "scania-risk48-v2"},
        {"threshold": 0.93},
        {"n_columns": 1},
        {"status": "PRODUCTION"},
        {"alias": "production"},
        {"artifact_path": "model/missing.joblib"},
    ],
)
def test_bad_selection_blocks_start_up_without_fallback(registry, monkeypatch, change):
    bad = {**registry["c1"], **change}
    with pytest.raises(ModelLoadError), client_for(bad, registry["tmp"], monkeypatch):
        pass


def test_incomplete_selection_is_refused(registry):
    s = {k: v for k, v in registry["c1"].items() if k != "run_id"}
    with pytest.raises(ModelLoadError, match="incomplete"):
        load_selected(s)


def test_rollback_v1_uses_its_own_threshold(registry, monkeypatch):
    """Same score 0.7: alert with C1 (0.657...), no alert with V1 (0.93); no constant."""
    tmp = registry["tmp"]
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", "agent-test-token")
    body = {**REQ, "constraints": {}}
    head = {"x-write-token": "agent-test-token"}
    with client_for(registry["c1"], tmp, monkeypatch, "c1.json") as c:
        d1 = c.post("/agent/proposals", json=body, headers=head).json()["proposal"]
    with client_for(registry["v1"], tmp, monkeypatch, "v1.json") as c:
        assert c.get("/health").json()["sha256_verified"] is False
        p = c.post("/predict", json=REQ).json()
        d0 = c.post("/agent/proposals", json=body, headers=head).json()["proposal"]
    assert p["threshold"] == 0.93 and p["alert"] is False
    assert d1["action"] == "INSPECTION_REVIEW" and d1["threshold"] == C1_THRESHOLD
    assert d0["action"] == "MONITOR" and d0["model_name"] == "scania-risk48"


def test_workflow_has_no_hard_coded_threshold():
    src = Path("scania/workflow.py") if Path("scania/workflow.py").exists() else None
    src = src or Path(__file__).resolve().parents[1] / "scania" / "workflow.py"
    assert "0.93" not in src.read_text()


def test_rights_idempotence_and_no_order_before_approval(registry, monkeypatch):
    import sqlite3
    from datetime import UTC, datetime, timedelta

    tmp = registry["tmp"]
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", "agent-test-token")
    digest = hashlib.sha256(b"approver-test-token").hexdigest()
    monkeypatch.setenv("SCANIA_APPROVERS", f"DEMO_APPROVER={digest}")
    start = datetime.now(UTC) + timedelta(days=1)
    constraints = {
        "slots": [{"start": start.isoformat(), "end": (start + timedelta(hours=2)).isoformat()}],
        "deadline": (start + timedelta(days=1)).isoformat(),
    }
    body = {**REQ, "constraints": constraints}
    agent = {"x-write-token": "agent-test-token"}
    human = {"x-write-token": "approver-test-token"}
    with client_for(registry["c1"], tmp, monkeypatch) as c:
        assert c.post("/agent/proposals", json=body).status_code == 403
        assert c.post("/agent/proposals", json=body, headers=human).status_code == 403
        d = c.post("/agent/proposals", json=body, headers=agent).json()["proposal"]
        again = c.post("/agent/proposals", json=body, headers=agent).json()["proposal"]
        assert d["draft_id"] == again["draft_id"]
        assert d["status"] == "PENDING_HUMAN_APPROVAL"
        with sqlite3.connect(tmp / "orders.db") as db:
            assert db.execute("SELECT count(*) FROM orders").fetchone()[0] == 0
        url = f"/gmao-mock/drafts/{d['draft_id']}/approve"
        assert c.post(url, json={}, headers=agent).status_code == 403
        order = c.post(url, json={}, headers=human).json()
        assert order["approver"] == "DEMO_APPROVER" and order["status"] == "OPEN"
        with sqlite3.connect(tmp / "orders.db") as db:
            assert db.execute("SELECT count(*) FROM orders").fetchone()[0] == 1


# --- Real final model on development vehicles only (skipped where data are absent) ---

ROOT = Path(__file__).resolve().parents[1]
MODEL = ROOT / "artifacts/scania-final-c1"
TTE = ROOT / "data/raw/scania/train_tte.csv"
READOUTS = ROOT / "data/raw/scania/train_operational_readouts.csv"
PROTOCOL = ROOT / "data/processed/scania-v2/protocol.json"
REAL = all(p.exists() for p in (MODEL / "model.joblib", READOUTS, TTE, PROTOCOL))


@pytest.mark.skipif(not REAL, reason="final model or development data not available")
def test_predict_matches_direct_predictions_on_development_vehicles(tmp_path):
    from scania.consolidated import process_vehicle
    from scania.diagnose import read_csv

    meta = json.loads((MODEL / "metadata.json").read_text())
    assert hashlib.sha256((MODEL / "model.joblib").read_bytes()).hexdigest() == meta["model_sha256"]
    b = joblib.load(MODEL / "model.joblib")
    reserved = set(json.loads(PROTOCOL.read_text())["reserved_ids"])
    tte = read_csv(TTE).set_index("vehicle_id")
    chunk = read_csv(READOUTS, nrows=30000)
    complete = sorted(set(chunk.vehicle_id) - {chunk.vehicle_id.max()})
    selected = {}  # causal features recomputed from the authentic readouts
    for vid in (v for v in complete if v not in reserved):
        end, event = tte.loc[vid, ["length_of_study_time_step", "in_study_repair"]]
        _, ev, feats = process_vehicle(vid, chunk[chunk.vehicle_id == vid], float(end), int(event))
        if ev:
            selected[vid] = next((p, row) for _, p, _, row in feats if p == ev["pos"])
        if len(selected) == 6:
            break
    assert len(selected) == 6 and not set(selected) & reserved
    sensors = sorted({c.split("__")[0] for c in b["columns"] if "__" in c})
    with TestClient(create_app(b, "1", tmp_path / "orders.db")) as c:
        for vid, (pos, values) in selected.items():
            h = chunk[chunk.vehicle_id == vid].sort_values("time_step").iloc[: pos + 1]
            obs = [
                {
                    "time_step": float(r.time_step),
                    "values": {k: (None if pd.isna(r[k]) else float(r[k])) for k in sensors},
                }
                for _, r in h.iterrows()
            ]
            got = c.post("/predict", json={"vehicle_id": int(vid), "observations": obs})
            assert got.status_code == 200, got.text
            row = pd.DataFrame([values])
            direct = float(b["model"].predict_proba(row[b["columns"]])[0, 1])
            r = got.json()
            assert np.isclose(r["risk_score"], direct, rtol=0, atol=1e-12)
            assert r["alert"] == (direct >= b["threshold"])
            assert r["threshold"] == C1_THRESHOLD
