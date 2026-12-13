import sys

import numpy as np
import pandas as pd
import pytest

from scania import early_stopping as es


def test_configs_differ_only_by_early_stopping():
    p0 = es.model("C0", 7).steps[-1][1].get_params()
    p1 = es.model("C1", 7).steps[-1][1].get_params()
    diff = {k for k in p0 if p0[k] != p1[k]}
    assert diff == {"early_stopping"}
    assert p0["early_stopping"] == "auto" and p1["early_stopping"] is False
    assert (p0["max_iter"], p0["max_leaf_nodes"], p0["l2_regularization"]) == (100, 15, 1)
    with pytest.raises(ValueError):
        es.model("C2", 1)


def test_folds_group_vehicles_and_are_stratified_and_deterministic():
    rng = np.random.default_rng(0)
    v = pd.DataFrame({"vehicle_id": np.arange(1000), "has_positive": rng.random(1000) < 0.1})
    a, b = es.assign_folds(v), es.assign_folds(v.sample(frac=1, random_state=3))
    assert a.equals(b)
    assert set(a) == set(range(5)) and a.index.is_unique
    pos = v.set_index("vehicle_id").has_positive
    per_fold = pos.groupby(a).sum()
    assert per_fold.max() - per_fold.min() <= 1


def test_vehicle_bootstrap_resamples_whole_vehicles_and_verdicts():
    rng = np.random.default_rng(1)
    groups = np.repeat(np.arange(300), 3)
    y = np.repeat((rng.random(300) < 0.15).astype(int), 3)
    w = np.full(len(y), 1 / 3)
    good = y + rng.normal(0, 0.4, len(y))
    bad = rng.normal(0, 1, len(y))
    r = es.vehicle_bootstrap(groups, y, w, {1: bad, 2: bad}, {1: good, 2: good}, n=100)
    assert r["verdict"] == "C1_better"
    assert r == es.vehicle_bootstrap(groups, y, w, {1: bad, 2: bad}, {1: good, 2: good}, n=100)
    same = es.vehicle_bootstrap(groups, y, w, {1: good}, {1: good}, n=50)
    assert same["verdict"] == "inconclusive" and same["point"] == 0


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "summary.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        es.main()
    assert (tmp_path / "summary.json").read_text() == "{}"
