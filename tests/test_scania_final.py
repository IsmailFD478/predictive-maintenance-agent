import json

import numpy as np
import pandas as pd
import pytest

from scania import consolidated_eval as ce
from scania import final_config as fc
from scania import final_evaluation as fe
from scania import final_model as fm
from scania import holdout_v1 as hv
from scania.consolidated import process_vehicle


def history(vid, n, seed=0):
    rng = np.random.default_rng(seed + vid)
    return pd.DataFrame(
        {
            "vehicle_id": vid,
            "time_step": np.cumsum(rng.uniform(1, 10, n)).round(1),
            "171_0": rng.normal(size=n),
            "666_0": np.where(rng.random(n) < 0.2, np.nan, rng.normal(size=n)),
        }
    )


def test_threshold_is_the_recorded_median_of_fold_thresholds():
    report = json.loads(fc.FINALIZATION_REPORT.read_text())
    folds = report["fold_thresholds"]["0.1"]
    assert folds["median"] == fc.THRESHOLD
    assert float(np.median(list(folds["per_fold"].values()))) == fc.THRESHOLD
    assert fc.ALERT_BUDGET_DEV == 0.10


@pytest.mark.parametrize("event", [0, 1])
def test_eval_row_matches_development_preparation(event):
    h = history(7, 30)
    end = float(h.time_step.max()) + (5 if event else 60)
    ev, feat = hv.eval_row(7, h, end, event)
    _, ref_ev, ref_feats = process_vehicle(7, h, end, event)
    assert ev == ref_ev or pd.Series(ev).equals(pd.Series(ref_ev))
    ref = {p: f for _, p, _, f in ref_feats}[ev["pos"]]
    assert list(feat) == list(ref)
    np.testing.assert_array_equal(np.array(list(feat.values())), np.array(list(ref.values())))
    assert feat["age"] == ev["time_step"]
    assert feat["history_count"] == ev["pos"] + 1


def test_eval_row_excludes_vehicle_without_evaluable_instant():
    h = history(3, 5)
    end = float(h.time_step.max()) + 10  # not repaired, < 48 steps of follow-up left
    assert hv.eval_row(3, h, end, 0) == (None, None)


def test_build_counts_exclusions_and_checks_causality(monkeypatch):
    monkeypatch.setattr(hv, "MIN_AVAILABLE_MB", 0)  # independent of the free memory of the host
    a, b = history(1, 20), history(2, 4)
    labels = pd.DataFrame(
        {
            "vehicle_id": [1, 2],
            "length_of_study_time_step": [a.time_step.max() + 3, b.time_step.max() + 1],
            "in_study_repair": [1, 0],
        }
    ).set_index("vehicle_id")
    ev, feats, info = hv.build({1, 2}, labels, iter([pd.concat([a, b], ignore_index=True)]))
    assert list(ev.vehicle_id) == [1]
    assert info["excluded_no_evaluable_instant"] == [2]
    assert (feats.age == feats.time_step).all()
    with pytest.raises(ValueError):
        hv.build({1}, labels, iter([a]))


def test_holdout_preparation_refuses_before_freeze(tmp_path, monkeypatch):
    with pytest.raises(PermissionError):
        hv.holdout_ready(confirm=False)
    monkeypatch.setattr(fc, "FREEZE_DOC", tmp_path / "missing.md")
    with pytest.raises(PermissionError):
        hv.holdout_ready(confirm=True)
    doc = tmp_path / "freeze.md"
    doc.write_text("x")
    monkeypatch.setattr(fc, "FREEZE_DOC", doc)
    monkeypatch.setattr(fc, "DEV_CHECK", tmp_path / "check.json")
    with pytest.raises(PermissionError):
        hv.holdout_ready(confirm=True)
    (tmp_path / "check.json").write_text(json.dumps({"identical": True}))
    monkeypatch.setattr(fc, "MODEL_DIR", tmp_path / "model")
    with pytest.raises(PermissionError, match="Final model"):
        hv.holdout_ready(confirm=True)


def test_verify_dev_refuses_overwrite(tmp_path):
    out = tmp_path / "check.json"
    out.write_text("{}")
    with pytest.raises(FileExistsError):
        hv.verify_dev(out)


def synthetic(n=600, d=6, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, d))
    X[rng.random((n, d)) < 0.1] = np.nan
    y = (np.nan_to_num(X[:, 0]) + rng.normal(size=n) > 1.5).astype(int)
    return X, y, np.full(n, 0.5)


def test_final_model_saved_with_provenance_and_reloads_identically(tmp_path):
    import joblib

    X, y, w = synthetic()
    m = ce.fit("C1", X, y, w, fc.SEED)
    cols = [f"c{i}" for i in range(X.shape[1])]
    meta = fm.save(m, cols, tmp_path / "final", {"git": {"commit": "x", "dirty": False}})
    assert meta["registered"] is False and meta["deployed"] is False
    assert meta["threshold"] == fc.THRESHOLD
    assert meta["columns_sha256"] == fm.columns_sha(cols)
    assert {"scikit-learn", "numpy", "pandas", "python"} <= set(meta["versions"])
    assert "max_leaf_nodes" in meta["estimator_params"]
    bundle = joblib.load(tmp_path / "final" / "model.joblib")
    np.testing.assert_array_equal(bundle["model"].predict_proba(X), m.predict_proba(X))
    assert bundle["columns"] == cols
    with pytest.raises(FileExistsError):
        fm.save(m, cols, tmp_path / "final", {})


def test_final_training_refuses_existing_output(tmp_path):
    with pytest.raises(FileExistsError):
        fm.run(out=tmp_path)


def test_final_metrics_threshold_and_bootstrap():
    rng = np.random.default_rng(1)
    n = 400
    y = (rng.random(n) < 0.1).astype(int)
    p = np.clip(0.4 * y + rng.random(n) * 0.8, 0, 1)
    ev = pd.DataFrame(
        {
            "target": y,
            "window_class": np.where(y == 1, rng.integers(1, 5, n), 0),
            "time_step": rng.uniform(0, 300, n),
        }
    )
    out = fe.final_metrics(ev, p, threshold=0.6)
    alert = p >= 0.6
    assert out["threshold"]["alert_share"] == pytest.approx(alert.mean())
    assert out["threshold"]["recall"] == pytest.approx(alert[y == 1].mean())
    lo, hi = out["ap_bootstrap"]["ci"]
    assert lo <= out["ap"] <= hi
    assert out["ap_bootstrap"]["ci_level"] == 95.0
    again = fe.final_metrics(ev, p, threshold=0.6)
    assert again["ap_bootstrap"] == out["ap_bootstrap"]


def test_final_evaluation_runs_once(tmp_path):
    report = tmp_path / "final.json"
    with pytest.raises(PermissionError):
        fe.evaluate(False, report)
    report.with_suffix(".started").write_text("started\n")
    with pytest.raises(FileExistsError):
        fe.evaluate(True, report)
    assert not report.exists()
