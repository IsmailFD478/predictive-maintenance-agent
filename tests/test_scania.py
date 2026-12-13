from datetime import UTC, datetime, timedelta

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.dummy import DummyClassifier

from scania.api import create_app
from scania.data import features, target48
from scania.workflow import Constraints, Slot, Store, run


@pytest.mark.parametrize(
    "t,end,event,want",
    [(0, 48, 1, 1), (0, 49, 1, 0), (3, 51, 0, 0), (3, 50, 0, None), (5, 5, 1, 1)],
)
def test_targets(t, end, event, want):
    assert target48(t, end, event) == want


@pytest.mark.parametrize("t,end,event", [(-1, 4, 1), (5, 4, 1), (0, float("nan"), 0), (0, 10, 2)])
def test_bad_targets(t, end, event):
    with pytest.raises(ValueError):
        target48(t, end, event)


def test_features_prefix_has_no_future():
    frame = pd.DataFrame({"time_step": [0, 2, 4], "anon": [1.0, 2.0, 999.0]})
    x = features(frame.iloc[:2])
    frame.loc[2, "anon"] = -9999
    assert x == features(frame.iloc[:2])
    assert x["anon__slope5"] == 0.5
    assert "vehicle_id" not in features(frame.assign(vehicle_id=3))


def test_duplicate_times():
    with pytest.raises(ValueError):
        features(pd.DataFrame({"time_step": [1, 1], "anon": [2, 3]}))


NOW = datetime(2026, 12, 12, tzinfo=UTC)


def prediction():
    return {
        "vehicle_id": 1,
        "time_step": 2.0,
        "model_version": "1",
        "risk_within_48_steps": 0.8,
        "threshold": 0.2,
        "data_incomplete": False,
    }


def constraints():
    return Constraints(
        slots=[Slot(start=NOW + timedelta(days=1), end=NOW + timedelta(days=1, hours=2))],
        deadline=NOW + timedelta(days=2),
    )


def test_agent_and_mock_approval_idempotent(tmp_path):
    state = run(prediction(), constraints(), NOW)
    assert state["trace"] == ["evaluate_risk", "find_available_slot", "prepare_work_order"]
    store = Store(tmp_path / "orders.db")
    a = store.save(state["draft"])
    b = store.save(state["draft"])
    assert a["draft_id"] == b["draft_id"]
    assert store.approve(a["draft_id"], "Asmaa", NOW) == store.approve(a["draft_id"], "Asmaa", NOW)
    with store.connect() as c:
        assert c.execute("SELECT count(*) FROM orders").fetchone()[0] == 1


def test_no_calendar_conversion_or_approval_without_slot(tmp_path):
    d = run(prediction(), Constraints(), NOW)["draft"]
    assert d["plan"]["slot"] is None
    s = Store(tmp_path / "orders.db")
    a = s.save(d)
    with pytest.raises(ValueError):
        s.approve(a["draft_id"], "Reviewer", NOW)


def test_data_quality_blocks_inspection():
    p = {**prediction(), "data_incomplete": True}
    s = run(p, constraints(), NOW)
    assert s["decision"]["action"] == "DATA_REVIEW"
    assert s["plan"]["slot"] is None


def test_unavailable_or_expired_slot():
    c = Constraints(
        slots=[
            Slot(start=NOW - timedelta(hours=2), end=NOW - timedelta(hours=1)),
            Slot(start=NOW + timedelta(hours=1), end=NOW + timedelta(hours=3), available=False),
        ],
        deadline=NOW + timedelta(days=2),
    )
    assert run(prediction(), c, NOW)["plan"]["slot"] is None


def test_api_schema_and_auth(tmp_path, monkeypatch):
    hist = pd.DataFrame({"time_step": [1.0, 2.0], "anon": [1.0, 2.0]})
    cols = list(features(hist))
    model = DummyClassifier(strategy="prior").fit(pd.DataFrame([features(hist)] * 2), [0, 1])
    bundle = {"model": model, "columns": cols, "threshold": 0.2}
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", "test-only-token")
    with TestClient(create_app(bundle, "1", tmp_path / "orders.db")) as c:
        req = {
            "vehicle_id": 1,
            "observations": [
                {"time_step": 1, "values": {"anon": 1}},
                {"time_step": 2, "values": {"anon": 2}},
            ],
        }
        assert c.get("/health").json()["model_version"] == "1"
        p = c.post("/predict", json=req)
        assert p.status_code == 200
        assert p.json()["rul"] is None
        assert c.post("/predict", json={**req, "observations": []}).status_code == 422
        assert (
            c.post(
                "/predict", json={**req, "observations": [{"time_step": 1, "values": {"wrong": 2}}]}
            ).status_code
            == 422
        )
        assert c.post("/agent/proposals", json={**req, "constraints": {}}).status_code == 403
        good = c.post(
            "/agent/proposals",
            json={**req, "constraints": {}},
            headers={"x-write-token": "test-only-token"},
        )
        assert good.status_code == 200
        assert len(good.json()["trace"]) == 3


def test_promotion_refuses_low_recall_and_ignores_test():
    from scania.promote import decision

    scores = [
        {"algorithm": "majority", "run_id": "base", "cost_per_vehicle": 0.3},
        {
            "algorithm": "gradient",
            "run_id": "chosen",
            "cost_per_vehicle": 0.2,
            "recall": 0.05,
            "precision": 0.2,
        },
    ]
    result = decision(scores, {"run_id": "chosen"}, 0.8, 0.2)
    assert not result["accepted"]
    assert result["reasons"] == ["recall_below_requirement"]


def test_prepare_real_format_fixture_censors_and_disjoint(tmp_path):
    from scania.data import prepare

    raw = tmp_path / "raw"
    raw.mkdir()
    for split, vid in [("train", 1), ("validation", 2), ("test", 3)]:
        pd.DataFrame(
            {"vehicle_id": [vid, vid], "time_step": [1.0, 60.0], "anon": [2.0, 4.0]}
        ).to_csv(raw / f"{split}_operational_readouts.csv", index=False)
        if split == "train":
            pd.DataFrame(
                {"vehicle_id": [vid], "length_of_study_time_step": [80.0], "in_study_repair": [0]}
            ).to_csv(raw / "train_tte.csv", index=False)
        else:
            pd.DataFrame({"vehicle_id": [vid], "class_label": [4]}).to_csv(
                raw / f"{split}_labels.csv", index=False
            )
    output = tmp_path / "processed"
    quality = prepare(raw, output)
    assert quality["train"]["excluded_censored"] == 1
    assert pd.read_parquet(output / "train.parquet").target.tolist() == [0]
    assert pd.read_parquet(output / "test.parquet").target.tolist() == [1]
    pd.DataFrame({"vehicle_id": [1], "class_label": [0]}).to_csv(
        raw / "test_labels.csv", index=False
    )
    pd.DataFrame({"vehicle_id": [1], "time_step": [1.0], "anon": [2.0]}).to_csv(
        raw / "test_operational_readouts.csv", index=False
    )
    with pytest.raises(ValueError, match="overlap"):
        prepare(raw, output)


def _bind_mounts():
    """Host bind mounts of compose.scania.yml as (service, host, target, mode)."""
    import posixpath
    from pathlib import Path

    import yaml

    spec = yaml.safe_load(
        (Path(__file__).resolve().parents[1] / "compose.scania.yml").read_text()
    )
    mounts = []
    for name, service in spec["services"].items():
        for volume in service.get("volumes", []):
            assert isinstance(volume, str), "update this test for long volume syntax"
            parts = volume.split(":")
            if not parts[0].startswith("."):
                continue  # named Docker volume, not a host directory
            mode = parts[2] if len(parts) > 2 else "rw"
            mounts.append((name, posixpath.normpath(parts[0]), parts[1], mode))
    return mounts


def test_compose_cannot_overwrite_local_v1_v2_artifacts():
    protected = ["artifacts/scania", "artifacts/scania-v2", "artifacts/scania-ablation"]
    mounts = _bind_mounts()
    for service, host, _target, _mode in mounts:
        for p in protected:
            # Neither the protected folder nor any parent of it may be mounted.
            assert host != p and not host.startswith(p + "/"), (service, host)
            assert not p.startswith(host + "/") and host != ".", (service, host)
    writable = {(s, h, t) for s, h, t, m in mounts if m != "ro"}
    assert writable == {("trainer", "artifacts/scania-docker", "/app/artifacts/scania")}
    assert ("api", "artifacts/scania-docker", "/models", "ro") in mounts
