import json

import numpy as np
import pandas as pd
import pytest

from scania.ablation import (
    FAMILIES,
    VARIANTS,
    at_budget,
    family,
    paired_bootstrap,
    run,
    variant_columns,
)
from scania.v2 import extract


def test_every_extracted_feature_has_a_family():
    h = pd.DataFrame(
        {
            "vehicle_id": [1, 1, 1],
            "time_step": [0.0, 2.0, 4.0],
            "171_0": [1.0, 2.0, 3.0],
            "167_0": [2.0, 4.0, 5.0],
            "167_1": [2.0, 12.0, 15.0],
        }
    )
    x = extract(h, {"Spec_0": "Cat1"})
    assert {family(c) for c in x} == set(FAMILIES)
    with pytest.raises(ValueError):
        family("171_0__unknown")


def test_variants_only_change_feature_families():
    cols = [
        "age_log",
        "history_log",
        "a__loglast",
        "a__missing5",
        "a__lograte",
        "h_0__fraction",
        "spec__Spec_0",
        "vehicle_id",
        "time_step",
        "target",
        "weight",
    ]
    v = variant_columns(cols)
    assert v["full"] == sorted(set(cols) - {"vehicle_id", "time_step", "target", "weight"})
    for name, fams in VARIANTS.items():
        assert "age_log" in v[name]
        assert {family(c) for c in v[name]} == set(fams)
    assert "a__lograte" not in v["without_rate"]
    assert set(v["core"]) == {"age_log", "history_log", "a__loglast", "a__missing5"}
    with pytest.raises(ValueError):
        variant_columns([c for c in cols if c != "spec__Spec_0"])


def test_budget_counts_are_exact():
    y = np.array([1, 0, 1, 0, 0, 0, 0, 0, 0, 1])
    p = np.array([0.9, 0.8, 0.7, 0.1, 0.1, 0.1, 0.1, 0.1, 0.1, 0.05])
    m = at_budget(y, p, 0.2)
    assert (m["alerts"], m["tp"], m["fp"], m["fn"]) == (2, 1, 1, 2)
    assert m["precision"] == 0.5 and m["recall"] == pytest.approx(1 / 3)


def test_paired_bootstrap_is_reproducible_and_paired():
    rng = np.random.default_rng(0)
    y = rng.integers(0, 2, 200)
    good = y + rng.normal(0, 0.5, 200)
    preds = {"full": good, "noise": rng.normal(size=200)}
    a = paired_bootstrap(y, preds, n=50, seed=1)
    assert a == paired_bootstrap(y, preds, n=50, seed=1)
    assert a["full"]["delta_vs_full"] == 0.0
    assert a["noise"]["delta_ci95"][1] < 0


def test_run_uses_fit_validation_only_and_never_overwrites(tmp_path, monkeypatch):
    import mlflow

    # A SQLite registry stores artifacts under ./mlruns: keep them out of the repository.
    monkeypatch.chdir(tmp_path)

    data = tmp_path / "data"
    data.mkdir()
    rng = np.random.default_rng(3)
    n = 160

    def frame(offset):
        y = np.array([0, 1] * (n // 2))
        return pd.DataFrame(
            {
                "age_log": rng.normal(size=n),
                "history_log": rng.normal(size=n),
                "s__loglast": y + rng.normal(0, 0.3, n),
                "s__missing5": np.zeros(n),
                "s__lograte": rng.normal(size=n),
                "h_0__fraction": rng.random(n),
                "spec__Spec_0": rng.choice(["A", "B"], n),
                "vehicle_id": np.arange(n) + offset,
                "time_step": np.full(n, 10.0),
                "target": y,
                "weight": np.ones(n),
            }
        )

    frame(0).to_parquet(data / "fit.parquet", index=False)
    frame(10_000).to_parquet(data / "validation.parquet", index=False)
    (data / "holdout.parquet").write_bytes(b"MUST NEVER BE READ")
    read = []
    original = pd.read_parquet
    monkeypatch.setattr(
        pd, "read_parquet", lambda p, *a, **k: read.append(p) or original(p, *a, **k)
    )
    out = tmp_path / "ablation"
    uri = "sqlite:///" + (tmp_path / "registry.db").as_posix()
    previous = mlflow.get_tracking_uri()
    try:
        summary = run(data, out, uri, bootstrap=20)
        client = mlflow.MlflowClient()
        assert client.search_registered_models() == []
    finally:
        mlflow.set_tracking_uri(previous)
    assert {p.name for p in map(type(data), read)} == {"fit.parquet", "validation.parquet"}
    assert (data / "holdout.parquet").read_bytes() == b"MUST NEVER BE READ"
    names = [r["variant"] for r in summary["results"]]
    assert names == list(VARIANTS)
    protocol = json.loads((out / "protocol.json").read_text())
    assert protocol["holdout_read"] is False and protocol["max_leaf_nodes"] == 31
    assert b"\r" not in (out / "results.json").read_bytes()
    full = summary["results"][0]
    assert full["top20_alerts"] == 32 and full["top20_tp"] + full["top20_fn"] == 80
    with pytest.raises(FileExistsError):
        run(data, out, uri, bootstrap=20)
