import sys

import numpy as np
import pandas as pd
import pytest

from scania import consolidated as c


def _readouts():
    rows = [
        {"vehicle_id": v, "time_step": float(10 * t), "s_1": float(t)}
        for v, n in ((1, 12), (2, 3), (3, 20), (4, 7))
        for t in range(n)
    ]
    return pd.DataFrame(rows)


def test_vehicle_blocks_rebuild_complete_vehicles_across_chunks():
    df = _readouts()
    chunks = [df.iloc[i : i + 5] for i in range(0, len(df), 5)]
    got = {v: len(h) for v, h in c.vehicle_blocks(chunks, {1, 3, 4})}
    assert got == {1: 12, 3: 20, 4: 7}


def test_vehicle_blocks_refuse_unsorted_input():
    df = _readouts().sample(frac=1, random_state=0)
    with pytest.raises(ValueError):
        list(c.vehicle_blocks([df.iloc[:10], df.iloc[10:]], {1, 2, 3, 4}))


def test_process_vehicle_is_causal_and_uses_l0_and_evaluable_eval():
    h = _readouts().query("vehicle_id == 1")
    inst, ev, feats = c.process_vehicle(1, h, end=130.0, event=1)
    assert [r["pos"] for r in inst] == list(c.select_l0(12))
    assert ev["target"] == int(130 - ev["time_step"] <= 48)
    for _, p, t, row in feats:
        assert row["age"] == t and row["history_count"] == p + 1
    _, ev2, _ = c.process_vehicle(2, _readouts().query("vehicle_id == 2"), end=25.0, event=0)
    assert ev2 is None


def test_folds_stratified_deterministic():
    v = pd.Series(np.arange(1000))
    y = pd.Series((np.arange(1000) % 25 == 0).astype(int), index=np.arange(1000))
    a, b = c.assign_folds(v, y), c.assign_folds(v.sample(frac=1, random_state=1), y)
    assert a.equals(b) and set(a) == set(range(5))
    assert y.groupby(a).sum().max() - y.groupby(a).sum().min() <= 1


def test_refuses_to_overwrite(tmp_path, monkeypatch):
    (tmp_path / "quality.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["x", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        c.main()
