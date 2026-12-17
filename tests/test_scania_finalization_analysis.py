import numpy as np
import pandas as pd
import pytest

from scania import finalization_analysis as fa


def test_top_mask_takes_ceil_share_of_highest():
    p = np.array([0.1, 0.9, 0.5, 0.7, 0.2])
    m = fa.top_mask(p, 0.3)
    assert m.sum() == 2
    assert set(np.flatnonzero(m)) == {1, 3}


def test_budget_table_counts_precision_recall():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 1])
    p = np.linspace(1, 0, 10)
    w = np.array([4, 0, 1, 0, 0, 0, 0, 0, 0, 2])
    row = fa.budget_table(y, p, w, budgets=(0.2,))[0]
    assert row["alerts"] == 2
    assert row["precision"] == pytest.approx(0.5)
    assert row["recall"] == pytest.approx(1 / 3)
    assert row["recall_window4"] == 1.0
    assert row["recall_window2"] == 0.0


def test_budget_for_recall_smallest_share():
    y = np.array([1, 0, 1, 0, 1, 0, 0, 0, 0, 0])
    p = np.linspace(1, 0, 10)
    out = fa.budget_for_recall(y, p, targets=(0.6, 1.0))
    assert out[0]["alert_share"] == pytest.approx(0.3)
    assert out[1]["alert_share"] == pytest.approx(0.5)
    assert out[1]["precision"] == pytest.approx(0.6)


def test_calibration_reports_overestimation():
    rng = np.random.default_rng(0)
    y = (rng.random(1000) < 0.05).astype(int)
    p = np.clip(0.5 + 0.1 * rng.standard_normal(1000), 0, 1)
    c = fa.calibration(y, p)
    assert c["mean_score"] > c["observed_rate"]
    assert c["brier"] > c["brier_constant_rate"]
    assert sum(d["n"] for d in c["deciles"]) == 1000


def test_fold_thresholds_median_applied():
    frame = pd.DataFrame(
        {
            "fold": [0] * 10 + [1] * 10,
            "s": np.r_[np.arange(10), np.arange(10)] / 10,
            "target": [0] * 9 + [1] + [0] * 9 + [1],
        }
    )
    out = fa.fold_thresholds(frame, "s", budgets=(0.1,))["0.1"]
    assert out["per_fold"][0] == out["per_fold"][1]
    assert out["median_applied_per_fold"][0]["recall"] == 1.0


def test_main_refuses_overwrite(tmp_path):
    out = tmp_path / "a.json"
    out.write_text("{}")
    with pytest.raises(FileExistsError):
        fa.main(["--out", str(out)])
