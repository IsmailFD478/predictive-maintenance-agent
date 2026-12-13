import sys
from pathlib import Path

import numpy as np
import pytest

from scania import diagnose


@pytest.mark.parametrize(
    "gap,want",
    [(0, 4), (6, 4), (6.1, 3), (12, 3), (12.1, 2), (24, 2), (24.1, 1), (48, 1), (48.1, 0)],
)
def test_window_class_follows_official_windows(gap, want):
    assert diagnose.window_class(gap) == want


@pytest.mark.parametrize(
    "name",
    [
        "test_labels.csv",
        "test_operational_readouts.csv",
        "test.parquet",
        "Test.parquet",
        "holdout.parquet",
    ],
)
def test_never_reads_official_test_or_holdout(tmp_path, name):
    # Fake files only: the guard must refuse before opening anything.
    path = tmp_path / name
    path.write_bytes(b"not data")
    with pytest.raises(PermissionError):
        diagnose.read_csv(path)
    with pytest.raises(PermissionError):
        diagnose.read_parquet(path)


def test_guard_allows_development_files(tmp_path):
    for name in ("train_tte.csv", "validation_labels.csv", "fit.parquet"):
        assert diagnose._guard(tmp_path / name) == tmp_path / name


def test_ranking_top_fractions_and_perfect_order():
    y = np.array([1] * 5 + [0] * 95)
    p = np.linspace(1, 0, 100)
    r = diagnose.ranking(y, p)
    assert r["average_precision"] == pytest.approx(1.0)
    assert r["roc_auc"] == pytest.approx(1.0)
    assert r["top5pct"] == {"flagged": 5, "tp": 5, "precision": 1.0, "recall": 1.0}
    assert r["top1pct"]["flagged"] == 1


def test_paired_bootstrap_is_deterministic_and_ordered():
    rng = np.random.default_rng(0)
    y = (rng.random(400) < 0.1).astype(int)
    good = y + rng.normal(0, 0.5, 400)
    noise = rng.normal(0, 1, 400)
    a = diagnose.bootstrap(y, {"good": good, "noise": noise}, n=200)
    b = diagnose.bootstrap(y, {"good": good, "noise": noise}, n=200)
    assert a == b
    lo, hi = a["good_minus_noise"]
    assert lo <= hi and lo > 0


def test_refuses_to_overwrite_existing_results(tmp_path, monkeypatch):
    (tmp_path / "diagnostic.json").write_text("{}")
    monkeypatch.setattr(sys, "argv", ["diagnose", "--out", str(tmp_path)])
    with pytest.raises(FileExistsError):
        diagnose.main()
    assert (tmp_path / "diagnostic.json").read_text() == "{}"
    assert Path(tmp_path).is_dir()
