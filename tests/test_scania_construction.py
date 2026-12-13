import sys

import numpy as np
import pandas as pd
import pytest

from scania import construction as c


def test_l0_is_v1_rule_and_l1_is_reproducible_draw():
    assert list(c.select_l0(5)) == [0, 1, 2, 3, 4]
    p = c.select_l0(40)
    assert len(p) == 8 and p[0] == 0 and p[-1] == 39
    a, b = c.select_l1(40, 1, 7), c.select_l1(40, 1, 7)
    assert np.array_equal(a, b) and len(set(a)) == 8 and a.min() >= 0 and a.max() < 40
    assert list(a) == sorted(a)
    assert not np.array_equal(a, c.select_l1(40, 2, 7))
    assert list(c.select_l1(3, 1, 7)) == [0, 1, 2]


def test_eval_draws_only_evaluable_targets():
    y = [None, 0, None, 1, None]
    picks = {c.select_eval(y, v) for v in range(200)}
    assert picks == {1, 3}
    assert c.select_eval(y, 5) == c.select_eval(y, 5)
    assert c.select_eval([None, None], 1) is None


def _toy():
    rows = []
    for vid, n in ((1, 12), (2, 3), (3, 20)):
        for t in range(n):
            rows.append(
                {"vehicle_id": vid, "time_step": float(10 * t), "s_1": float(t), "s_2": np.nan}
            )
    labels = pd.DataFrame(
        {
            "vehicle_id": [1, 2, 3],
            "length_of_study_time_step": [130.0, 25.0, 300.0],
            "in_study_repair": [1, 0, 0],
        }
    )
    return pd.DataFrame(rows), labels


def test_build_is_causal_and_censoring_matches_target48():
    frame, labels = _toy()
    inst, ev, feats = c.build(frame, labels)
    assert np.array_equal(feats.age, feats.time_step)
    assert np.array_equal(feats.history_count, feats.pos + 1.0)
    # vehicle 2: not repaired, < 48 steps of follow-up everywhere -> nothing evaluable
    assert 2 not in set(ev.vehicle_id)
    assert not inst[inst.vehicle_id == 2].included.any()
    v1 = ev.set_index("vehicle_id").loc[1]
    assert v1.target == int(130 - v1.time_step <= 48)
    l0 = c.training_frame(inst, feats, "L0")
    assert np.allclose(l0.groupby("vehicle_id").weight.sum(), 1)


def test_compare_l0_detects_differences():
    frame, labels = _toy()
    inst, _, feats = c.build(frame, labels)
    l0 = c.training_frame(inst, feats, "L0")
    ref = l0.drop(columns="pos").copy()
    ref["target"] = ref.target.astype("int64")
    assert c.compare_l0(l0, ref)["identical"]
    bad = ref.copy()
    bad.loc[0, "s_1__last"] += 1e-12
    r = c.compare_l0(l0, bad)
    assert not r["identical"] and r["value_mismatches"] == 1
    nan = ref.copy()
    nan.loc[0, "s_1__last"] = np.nan
    assert c.compare_l0(l0, nan)["nan_mismatches"] == 1


def test_fold_check_refuses_leakage():
    frame, labels = _toy()
    inst, ev, _ = c.build(frame, labels)
    folds = pd.Series({1: 0, 2: 1, 3: 1}, name="fold")
    assert c.check_folds(inst, ev, folds)["evaluated_vehicles_in_their_training_set"] == 0
    leaky = inst.copy()
    leaky.loc[leaky.index[0], "vehicle_id"] = 99  # vehicle without fold
    with pytest.raises(ValueError):
        c.check_folds(leaky, ev, folds)


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "quality.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        c.main()
    assert (tmp_path / "quality.json").read_text() == "{}"
