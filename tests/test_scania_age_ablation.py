import sys

import numpy as np
import pytest

from scania import age_ablation as ab


def test_variant_b_removes_exactly_the_time_columns():
    ref = ["a__last", "age", "b__slope5", "history_count"]
    assert ab.columns(ref, "A") == ref
    assert ab.columns(ref, "B") == ["a__last", "b__slope5"]
    with pytest.raises(ValueError):
        ab.columns(["a__last"], "B")
    with pytest.raises(ValueError):
        ab.columns(ref, "C")


def test_model_parameters_match_v1_gradient_candidate():
    est = ab.gradient(42).steps[-1][1]
    p = est.get_params()
    assert (p["max_iter"], p["max_leaf_nodes"], p["l2_regularization"]) == (100, 15, 1)
    assert p["class_weight"] == "balanced" and p["random_state"] == 42
    assert p["early_stopping"] == "auto"  # default kept, as in scania/train.py


def test_paired_delta_verdicts_and_determinism():
    rng = np.random.default_rng(0)
    y = (rng.random(600) < 0.1).astype(int)
    good = y + rng.normal(0, 0.4, 600)
    bad = rng.normal(0, 1, 600)
    better = ab.paired_delta(y, bad, good, n=200)
    assert better["verdict"] == "B_better" and better == ab.paired_delta(y, bad, good, n=200)
    assert ab.paired_delta(y, good, bad, n=200)["verdict"] == "B_worse"
    same = ab.paired_delta(y, good, good, n=200)
    assert same["verdict"] == "inconclusive" and same["point"] == 0


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "summary.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        ab.main()
    assert (tmp_path / "summary.json").read_text() == "{}"
