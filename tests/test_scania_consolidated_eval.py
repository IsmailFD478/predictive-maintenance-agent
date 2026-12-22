import sys

import numpy as np
import pandas as pd
import pytest
from sklearn.utils.class_weight import compute_sample_weight

from scania import consolidated_eval as ce
from scania.early_stopping import model as c1_reference


def _data(n=600, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, 6))
    X[rng.random((n, 6)) < 0.1] = np.nan
    y = (np.nan_to_num(X[:, 0]) + rng.normal(0, 1, n) > 1.6).astype(int)
    w = 1 / rng.integers(1, 9, n)  # per-vehicle weights 1/k
    return pd.DataFrame(X, columns=[f"f{i}" for i in range(6)]), y, w


def test_weights_reproduce_hgb_balanced_weights_exactly():
    _, y, w = _data()
    expected = w * compute_sample_weight("balanced", y)
    assert np.array_equal(ce.fit_weights(w, y), expected)
    with pytest.raises(ValueError):
        ce.fit_weights(w[:3], np.zeros(3))


def test_explicit_weights_reproduce_c1_predictions():
    X, y, w = _data()
    ref = c1_reference("C1", 42)  # class_weight="balanced" + vehicle weights
    ref.fit(X, y, histgradientboostingclassifier__sample_weight=w)
    ours = ce.fit("C1", X, y, w)  # class_weight=None + explicit common weights
    assert ours.steps[-1][1].class_weight is None
    assert np.array_equal(ref.predict_proba(X), ours.predict_proba(X))


def test_all_configs_disable_internal_balancing_and_share_weights():
    for c in ce.CONFIGS:
        assert ce.make_model(c).steps[-1][1].get_params()["class_weight"] is None
    X, y, w = _data()
    for c in ce.CONFIGS:
        assert ce.fit(c, X, y, w).predict_proba(X).shape == (len(y), 2)


def test_select_rule():
    def comp(a, b):
        return {"R_minus_C1": {"verdict": a}, "C1_minus_LR": {"verdict": b}}

    assert ce.select(comp("positive", "positive"))["experimental_reference"] == "R"
    assert ce.select(comp("inconclusive", "positive"))["experimental_reference"] == "C1"
    assert ce.select(comp("negative", "negative"))["notes"][0].startswith("LR better")
    assert not ce.select(comp("positive", "positive"))["promoted_or_registered"]


def test_paired_bootstrap_uses_corrected_interval():
    rng = np.random.default_rng(3)
    y = (rng.random(800) < 0.1).astype(int)
    good, bad = y + rng.normal(0, 0.3, 800), rng.normal(0, 1, 800)
    r = ce.paired_bootstrap(y, bad, good, n=200)
    assert r["verdict"] == "positive" and r["ci_level"] == 97.5
    assert r == ce.paired_bootstrap(y, bad, good, n=200)


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "summary.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        ce.main()


def test_load_features_matches_pandas(tmp_path):
    rng = np.random.default_rng(5)
    df = pd.DataFrame(
        {
            "vehicle_id": np.repeat([1, 2, 3], 5),
            "pos": np.tile(range(5), 3),
            "time_step": rng.random(15),
        }
    )
    cols = ["b", "a", "c"]
    for c in cols:
        df[c] = rng.normal(size=15)
    df.loc[3, "a"] = np.nan
    df.to_parquet(tmp_path / "f.parquet", index=False)
    key, X = ce.load_features(tmp_path / "f.parquet", sorted(cols), batch=4)
    assert np.array_equal(X, df[sorted(cols)].to_numpy(), equal_nan=True)
    assert list(key) == list(zip(df.vehicle_id, df.pos, strict=True))


def test_watchdog_samples_memory(tmp_path, monkeypatch):
    import time

    # Below the real reserve the watchdog ends the whole pytest process (os._exit).
    monkeypatch.setattr(ce, "MIN_AVAILABLE_MB", 0)
    dog = ce.Watchdog(tmp_path, period=0.01).start()
    dog.reset("probe")
    time.sleep(0.1)
    w = dog.window()
    dog.stop()
    assert w["peak_rss_mb"] > 0 and w["min_available_mb"] > 0
    assert not (tmp_path / "STOPPED.json").exists()
