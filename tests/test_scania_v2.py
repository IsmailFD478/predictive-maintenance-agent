import numpy as np
import pandas as pd
import pytest

from scania.v2 import choose_threshold, extract, fit_pipeline, label, prepare, reserve


@pytest.mark.parametrize(
    "t,end,event,want", [(0, 48, 1, 1), (0, 49, 1, 0), (1, 49, 0, 0), (1, 48, 0, None)]
)
def test_censoring(t, end, event, want):
    assert label(t, end, event) == want


def test_histograms_and_causal_rates():
    h = pd.DataFrame(
        {
            "vehicle_id": [1, 1, 1],
            "time_step": [0, 2, 4],
            "a_0": [2.0, 4.0, 999.0],
            "a_1": [2.0, 12.0, 999.0],
        }
    )
    x = extract(h.iloc[:2], {"spec": "Cat1"})
    assert x["a_0__fraction"] == 0.25
    assert x["a_1__fraction"] == 0.75
    assert x["a_0__lograte"] == np.log1p(1.0)
    assert x["spec__spec"] == "Cat1"
    h.loc[2, "a_0"] = -99999
    assert x == extract(h.iloc[:2], {"spec": "Cat1"})
    assert "vehicle_id" not in x and "target" not in x


def test_reset_not_negative_rate():
    x = extract(pd.DataFrame({"time_step": [0.0, 1.0], "a_0": [10.0, 2.0]}))
    assert x["a_0__negative_delta"] == 1
    assert np.isnan(x["a_0__lograte"])


def test_holdout_never_contains_v1_vehicles():
    labs = pd.DataFrame(
        {
            "vehicle_id": range(6000),
            "length_of_study_time_step": [100.0] * 6000,
            "in_study_repair": [0] * 6000,
        }
    )
    old = set(labs.sample(n=5000, random_state=42).vehicle_id)
    train, test = reserve(labs)
    assert len(test) == 200
    assert not (old & test)
    assert not (train & test)
    assert train | test == set(range(6000))


def test_threshold_gate_does_not_force_acceptance():
    y = np.array([0] * 90 + [1] * 10)
    t, m, accepted = choose_threshold(y, np.ones(100) * 0.5)
    assert not accepted and m["recall"] == 1 and m["precision"] == 0.1
    assert t == 0.5


def test_pipeline_unknown_specifications_are_supported():
    n = 100
    frame = pd.DataFrame(
        {
            "f": np.arange(n),
            "spec__engine": ["Cat0"] * 50 + ["Cat1"] * 50,
            "target": [0] * 50 + [1] * 50,
            "weight": np.ones(n),
        }
    )
    model = fit_pipeline(frame, ["f", "spec__engine"], 15)
    future = pd.DataFrame({"f": [51.0], "spec__engine": ["Unknown"]})
    assert np.isfinite(model.predict_proba(future)).all()


def test_bad_time_rejected():
    with pytest.raises(ValueError):
        label(10, 9, 1)
    with pytest.raises(ValueError):
        extract(pd.DataFrame({"time_step": [1, 1], "a_0": [1, 2]}))


def test_prepare_never_opens_official_test(tmp_path, monkeypatch):
    import scania.v2 as module

    # Small fixture overrides the 5000-vehicle historical exclusion, not production protocol.
    raw = tmp_path / "raw"
    raw.mkdir()
    labs = pd.DataFrame(
        {
            "vehicle_id": [1, 2, 3, 4],
            "length_of_study_time_step": [200.0, 200.0, 200.0, 500.0],
            "in_study_repair": [1, 0, 1, 0],
        }
    )
    labs.to_csv(raw / "train_tte.csv", index=False)
    pd.DataFrame({"vehicle_id": [1, 2, 3, 4], "engine": ["A", "B", "A", "B"]}).to_csv(
        raw / "train_specifications.csv", index=False
    )
    pd.DataFrame(
        {
            "vehicle_id": [1, 1, 2, 2, 3, 3, 4, 4],
            "time_step": [0, 180] * 4,
            "a_0": [1, 2] * 4,
            "a_1": [1, 3] * 4,
        }
    ).to_csv(raw / "train_operational_readouts.csv", index=False)
    pd.DataFrame({"vehicle_id": [9], "class_label": [1]}).to_csv(
        raw / "validation_labels.csv", index=False
    )
    pd.DataFrame({"vehicle_id": [9], "engine": ["C"]}).to_csv(
        raw / "validation_specifications.csv", index=False
    )
    pd.DataFrame(
        {"vehicle_id": [9, 9], "time_step": [0, 3], "a_0": [1, 2], "a_1": [2, 3]}
    ).to_csv(raw / "validation_operational_readouts.csv", index=False)
    monkeypatch.setattr(module, "reserve", lambda _: ({1, 2, 3}, {4}))
    out = tmp_path / "processed"
    prepare(raw, out, 3)
    assert (out / "fit.parquet").exists() and (out / "holdout.parquet").exists()
    tr = pd.read_parquet(out / "fit.parquet")
    hold = pd.read_parquet(out / "holdout.parquet")
    assert not set(tr.vehicle_id) & set(hold.vehicle_id)
    assert pd.read_parquet(out / "validation.parquet").target.tolist() == [1]


def test_training_logs_registry_without_reading_holdout(tmp_path, monkeypatch):
    import json

    # A SQLite registry stores artifacts under ./mlruns: keep them out of the repository.
    monkeypatch.chdir(tmp_path)

    import mlflow
    from mlflow.telemetry.utils import is_telemetry_disabled

    from scania.v2 import train

    assert is_telemetry_disabled()
    data = tmp_path / "data"
    data.mkdir()
    n = 120
    frame = pd.DataFrame(
        {
            "sensor__loglast": np.linspace(0, 1, n),
            "spec__engine": ["CatA"] * n,
            "vehicle_id": range(n),
            "time_step": [10.0] * n,
            "target": [0, 1] * 60,
            "weight": np.ones(n),
        }
    )
    frame.to_parquet(data / "fit.parquet", index=False)
    frame.assign(vehicle_id=np.arange(n) + 1000).to_parquet(
        data / "validation.parquet", index=False
    )
    (data / "holdout.parquet").write_bytes(b"MUST NEVER BE READ BY TRAINING")
    (data / "protocol.json").write_text(json.dumps({"seed": 42, "test_fixture": True}))
    out = tmp_path / "models"
    uri = "sqlite:///" + (tmp_path / "registry.db").as_posix()
    previous = mlflow.get_tracking_uri()
    try:
        train(data, out, uri)
        selection = json.loads((out / "selection.json").read_text())
        assert selection["feature_schema"] == 2
        assert selection["status"] == "RESEARCH_ONLY"
        version = mlflow.MlflowClient().get_model_version(
            selection["name"], selection["version"]
        )
        assert version.run_id == selection["run_id"]
        assert (
            data / "holdout.parquet"
        ).read_bytes() == b"MUST NEVER BE READ BY TRAINING"
    finally:
        mlflow.set_tracking_uri(previous)
