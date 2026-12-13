import sys

import numpy as np
import pandas as pd
import pytest

from scania import construction_eval as ce


def test_top_k_precision_and_recall():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 0])
    p = np.linspace(1, 0, 10)
    r = ce.top_k(y, p, 0.2)
    assert r == {"precision": 0.5, "recall": 0.5, "k": 2}


def test_metrics_window_auc():
    ev = pd.DataFrame(
        {"target": [1, 1, 0, 0, 0], "window_class": [1, 4, 0, 0, 0], "time_step": [1.0, 2, 3, 4, 5]}
    )
    m = ce.metrics(ev, np.array([0.9, 0.1, 0.5, 0.4, 0.3]))
    assert m["roc_auc_window1"] == 1.0 and m["roc_auc_window4"] == 0.0
    assert m["roc_auc_window2"] is None and m["positives_window4"] == 1


def test_bootstrap_delta_verdicts_and_determinism():
    rng = np.random.default_rng(0)
    y = (rng.random(600) < 0.1).astype(int)
    good, bad = y + rng.normal(0, 0.3, 600), rng.normal(0, 1, 600)
    r = ce.bootstrap_delta(y, bad, {"a": good, "b": good}, n=100)
    assert r["verdict"] == "L1_better"
    assert r == ce.bootstrap_delta(y, bad, {"a": good, "b": good}, n=100)
    same = ce.bootstrap_delta(y, good, {"a": good}, n=50)
    assert same["verdict"] == "inconclusive" and same["point"] == 0


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "summary.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        ce.main()
    assert (tmp_path / "summary.json").read_text() == "{}"
