import sys
import tracemalloc

import numpy as np
import pandas as pd

from scania import consolidated_eval as ce
from scania import consolidated_run as cr


def _fake(n=4000, d=40, seed=0):
    rng = np.random.default_rng(seed)
    X = rng.normal(size=(n, d)) * rng.uniform(0.1, 50, d)
    X[rng.random((n, d)) < 0.15] = np.nan
    y = (np.nan_to_num(X[:, 0]) / 10 + rng.normal(0, 1, n) > 1.5).astype(int)
    w = 1 / rng.integers(1, 9, n)
    return X, y, w


def test_lr_low_copy_is_identical_and_keeps_solver_and_parameters():
    X, y, w = _fake()
    a, b = ce.make_model("LR"), ce.make_model("LR", low_copy=True)
    pa_, pb = a.steps[-1][1].get_params(), b.steps[-1][1].get_params()
    assert repr(a.steps[1][1]) == repr(b.steps[1][1]).replace("copy=False", "").replace("(, ", "(")
    assert pa_ == pb and pb["solver"] == "lbfgs" and pb["C"] == 1.0
    ma = ce.fit("LR", X.copy(), y, w)
    mb = ce.fit("LR", X.copy(), y, w, low_copy=True)
    assert np.array_equal(ma.steps[-1][1].coef_, mb.steps[-1][1].coef_)
    assert np.array_equal(ma.predict_proba(X.copy()), mb.predict_proba(X.copy()))
    assert ma.steps[-1][1].coef_.dtype == np.float64


def test_lr_low_copy_allocates_less_memory():
    X, y, w = _fake(n=5000, d=240)  # many columns, as in the real data (422)
    peaks = {}
    for low in (False, True):
        data = X.copy()
        tracemalloc.start()
        ce.fit("LR", data, y, w, low_copy=low)
        peaks[low] = tracemalloc.get_traced_memory()[1]
        tracemalloc.stop()
    # the whole-matrix masked sort (~3.4 X) and the two output copies are avoided
    assert peaks[True] < 1.5 * X.nbytes < peaks[False]


def test_c1_and_r_untouched_by_low_copy():
    for c in ("C1", "R"):
        assert repr(ce.make_model(c)) == repr(ce.make_model(c, low_copy=True))


def test_block_median_imputer_matches_simple_imputer_bit_for_bit():
    from sklearn.impute import SimpleImputer

    X, _, _ = _fake(n=1001, d=95)
    X[:, 7] = np.nan  # empty feature, kept as 0
    X[:500, 8] = np.nan  # even / odd valid counts
    ref = SimpleImputer(strategy="median", keep_empty_features=True).fit(X)
    ours = ce.BlockMedianImputer(block=40).fit(X)
    assert np.array_equal(ref.statistics_, ours.statistics_)
    expected = ref.transform(X)
    data = X.copy()
    out = ours.transform(data)
    assert np.array_equal(out, expected) and np.shares_memory(out, data)


def test_order_is_c1_check_r_lr():
    names = [c for c, _, _ in cr.ORDER]
    assert names == ["C1"] * 6 + ["R"] * 5 + ["LR"] * 5
    assert cr.ORDER[5] == ("C1", 0, ce.CHECK_SEED)


def test_load_rows_returns_requested_rows_in_order(tmp_path):
    rng = np.random.default_rng(2)
    df = pd.DataFrame({"vehicle_id": np.arange(25), "pos": 0, "time_step": rng.random(25)})
    for c in ("b", "a"):
        df[c] = rng.normal(size=25)
    df.loc[4, "a"] = np.nan
    df.to_parquet(tmp_path / "f.parquet", index=False)
    rows = np.array([24, 3, 4, 10, 0])
    got = cr.load_rows(tmp_path / "f.parquet", ["a", "b"], rows, batch=7)
    assert np.array_equal(got, df[["a", "b"]].to_numpy()[rows], equal_nan=True)


def test_supervisor_measures_and_kills_on_breach(monkeypatch):
    monkeypatch.setattr(ce, "MIN_AVAILABLE_MB", 0)  # independent of the free memory of the host
    ok = cr.supervise(
        [sys.executable, "-c", "x = bytearray(50 * 2**20); import time; time.sleep(0.5)"],
        period=0.05,
    )
    assert ok["returncode"] == 0 and ok["breach"] is None and ok["peak_tree_rss_mb"] >= 40
    monkeypatch.setattr(ce, "MIN_AVAILABLE_MB", 10**9)  # force a breach
    stopped = cr.supervise([sys.executable, "-c", "import time; time.sleep(30)"], period=0.05)
    assert stopped["breach"] is not None and stopped["seconds"] < 20
