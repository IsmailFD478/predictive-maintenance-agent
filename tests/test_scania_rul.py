import hashlib
import json

import joblib
import numpy as np
import pytest
from fastapi.testclient import TestClient
from sksurv.functions import StepFunction

from scania import rul
from scania.api import create_app
from scania.rul_train import allowed, target
from tests.test_scania_api_c1 import REQ, bundle


class FixtureModel:
    feature_names_in_ = np.array(["age", "anon__last"])

    def predict_survival_function(self, x):
        assert x.iloc[0].tolist() == [2, 2]
        return [StepFunction(np.array([1, 48, 96, 192]), np.array([1, 0.8, 0.7, 0.3]))]


def test_right_censoring():
    assert target(2, 11, 0) == (False, 9)
    assert target(2, 11, 1) == (True, 9)
    assert target(2, 2, 0) is None
    with pytest.raises(ValueError):
        target(2, 11, 2)


def test_positive_filter_before_decoding(tmp_path):
    path = tmp_path / "synthetic.csv"
    path.write_bytes(b"id,x\n11,\xff\n1,ok\n")
    assert list(allowed(path, {b"1"})) == [(b"1", b"ok\n")]


@pytest.fixture
def selection(tmp_path, monkeypatch):
    model = tmp_path / "model.joblib"
    joblib.dump(FixtureModel(), model)
    meta = tmp_path / "metadata.json"
    meta.write_text(
        json.dumps(
            {
                "columns": ["age", "anon__last"],
                "status": "RESEARCH_ONLY",
                "model_sha256": hashlib.sha256(model.read_bytes()).hexdigest(),
                "horizons": [48, 96],
            }
        )
    )
    monkeypatch.setenv("SCANIA_RUL_DIR", str(tmp_path))
    monkeypatch.setenv("SCANIA_RUL_META_SHA256", hashlib.sha256(meta.read_bytes()).hexdigest())
    return model


def test_rul_contract_no_future(tmp_path, selection):
    with TestClient(create_app(bundle(0.5), "demo", tmp_path / "test.db")) as c:
        result = c.post("/rul", json=REQ).json()
        assert result["available"] and result["origin"] == 2
        assert result["status"] == "RESEARCH_ONLY"
        assert result["unit"] == "ANONYMIZED_STEP"
        assert [s["probability"] for s in result["survival"]] == [0.8, 0.7]
        assert result["quantiles"] == {"q25": 96, "q50": None, "q75": None}
        assert "96" in result["null_reason"]
        future = {"time_step": 3, "values": {"anon": 999}}
        assert (
            c.post("/rul", json={**REQ, "observations": [future, *REQ["observations"]]}).json()
            == result
        )
        assert not c.post("/rul", json={**REQ, "observations": [future]}).json()["available"]
        assert c.post("/rul", json={**REQ, "observations": [future, future]}).status_code == 422


def test_bad_hash_never_deserialized(selection, monkeypatch, tmp_path):
    selection.write_bytes(b"different")
    monkeypatch.setattr(joblib, "load", lambda *args: pytest.fail("unsafe load"))
    with TestClient(create_app(bundle(0.5), "demo", tmp_path / "test.db")) as c:
        assert not c.post("/rul", json=REQ).json()["available"]
        assert c.post("/predict", json=REQ).json()["risk_score"] == 0.7


def test_optional(monkeypatch):
    monkeypatch.delenv("SCANIA_RUL_DIR", raising=False)
    assert rul.load() is None
