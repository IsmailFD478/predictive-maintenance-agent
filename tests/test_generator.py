"""Tests du générateur synthétique (physique, défauts, reproductibilité)."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from common.config import FleetConfig, load_fleet_config
from simulator.defects import MAIN_SENSORS, SENSOR_GROUPS
from simulator.generate import RunOutput, generate_fleet, generate_trajectories, main
from simulator.physics import MEASURE_COLS

FLEET_PATH = Path(__file__).resolve().parents[1] / "config" / "fleet.yaml"
END = pd.Timestamp("2026-12-07 12:00", tz="UTC")


@pytest.fixture(scope="module")
def fleet() -> FleetConfig:
    return load_fleet_config(FLEET_PATH)


@pytest.fixture(scope="module")
def run(fleet: FleetConfig) -> RunOutput:
    return generate_fleet(fleet, seed=123, end=END, days=10)


def test_same_seed_same_data(fleet: FleetConfig) -> None:
    a = generate_fleet(fleet, seed=5, end=END, days=2, machine_ids=["PUMP-01"])
    b = generate_fleet(fleet, seed=5, end=END, days=2, machine_ids=["PUMP-01"])
    pd.testing.assert_frame_equal(a.clean, b.clean)
    assert a.messages is not None and b.messages is not None
    pd.testing.assert_frame_equal(a.messages, b.messages)
    assert a.labels is not None and b.labels is not None
    pd.testing.assert_frame_equal(a.labels, b.labels)


def test_different_seed_different_data(fleet: FleetConfig) -> None:
    a = generate_fleet(fleet, seed=5, end=END, days=2, machine_ids=["PUMP-01"])
    b = generate_fleet(fleet, seed=6, end=END, days=2, machine_ids=["PUMP-01"])
    assert not np.allclose(a.clean["temperature_c"], b.clean["temperature_c"])


def test_machine_subset_is_stable(fleet: FleetConfig, run: RunOutput) -> None:
    """Générer une seule machine redonne exactement ses données du run complet."""
    alone = generate_fleet(fleet, seed=123, end=END, days=10, machine_ids=["MOTOR-01"])
    full = run.clean[run.clean["machine_id"] == "MOTOR-01"].reset_index(drop=True)
    pd.testing.assert_frame_equal(alone.clean, full)


def test_grid_and_end(run: RunOutput) -> None:
    times = run.clean.groupby("machine_id")["time"]
    assert (times.max() == END - pd.Timedelta(minutes=1)).all()
    assert (times.count() == 10 * 24 * 60).all()


def test_clean_values_within_physical_bounds(fleet: FleetConfig, run: RunOutput) -> None:
    for machine in fleet.machines:
        data = run.clean[run.clean["machine_id"] == machine.id]
        bounds = fleet.machine_types[machine.type].bounds
        for sensor in MAIN_SENSORS:
            low, high = bounds[sensor]  # type: ignore[index]
            assert data[sensor].between(low, high).all(), (machine.id, sensor)


def test_degradation_scenarios(fleet: FleetConfig, run: RunOutput) -> None:
    metas = {m["machine_id"]: m for m in run.machines_meta}
    pump = metas["PUMP-01"]
    failure = pd.Timestamp(pump["failure_time"])
    assert END + pd.Timedelta(days=3) <= failure <= END + pd.Timedelta(days=6)
    assert pd.Timestamp(pump["drift_onset"]) < END
    assert metas["PUMP-02"]["failure_time"] is None

    data = run.clean[run.clean["machine_id"] == "PUMP-01"].set_index("time")
    last = data.index[-1]
    assert data["rul_hours"].iloc[-1] == pytest.approx((failure - last) / pd.Timedelta(hours=1))
    running = data[data["running"]]
    first_day = running.iloc[: 16 * 60]
    last_day = running.iloc[-16 * 60 :]
    # défaut de roulement : la bande haute fréquence monte nettement plus que la 1×
    hf_gain = last_day["vib_hf"].mean() / first_day["vib_hf"].mean()
    x1_gain = last_day["vib_1x"].mean() / first_day["vib_1x"].mean()
    assert hf_gain > 1.3
    assert hf_gain > x1_gain

    healthy = run.clean[run.clean["machine_id"] == "PUMP-02"]
    assert (healthy["health_index"] == 0).all()
    assert healthy["rul_hours"].isna().all()


def test_machine_stopped_outside_shifts(run: RunOutput) -> None:
    stopped = run.clean[~run.clean["running"]]
    assert (stopped["rpm"] == 0).all()
    assert (stopped["load"] == 0).all()


def test_corruption_only_where_labelled(run: RunOutput) -> None:
    """Toute différence entre série diffusée et vérité correspond à un défaut étiqueté."""
    assert run.messages is not None and run.labels is not None
    labels = run.labels
    for machine_id, truth in run.clean.groupby("machine_id"):
        truth = truth.set_index("time")
        msgs = run.messages[run.messages["machine_id"] == machine_id]
        msgs = msgs.drop_duplicates("emitted_at").set_index("emitted_at")
        sent = msgs.reindex(truth.index)
        labs = labels[labels["machine_id"] == machine_id]

        # lignes absentes = rafales 'missing' exactement
        missing = sent["machine_id"].isna().to_numpy()
        expected = np.zeros(len(truth), dtype=bool)
        for lab in labs[labs["defect"] == "missing"].itertuples():
            expected |= np.asarray((truth.index >= lab.start) & (truth.index <= lab.end))
        np.testing.assert_array_equal(missing, expected)

        # horodatage modifié = 'clock_skew' exactement
        skewed = sent["time"].notna() & (sent["time"] != sent.index)
        assert skewed.sum() == (labs["defect"] == "clock_skew").sum()

        for sensor in MAIN_SENSORS:
            labelled = np.zeros(len(truth), dtype=bool)
            sensor_labs = labs[labs["sensor"] == sensor]
            for lab in sensor_labs.itertuples():
                labelled |= np.asarray((truth.index >= lab.start) & (truth.index <= lab.end))
            for col in SENSOR_GROUPS[sensor]:
                a, b = sent[col].to_numpy(), truth[col].to_numpy()
                differs = ~missing & ~((a == b) | (np.isnan(a) & np.isnan(b)))
                assert not np.any(differs & ~labelled), (machine_id, col)


def test_scenario_sensor_fault(run: RunOutput) -> None:
    assert run.labels is not None
    scenario = run.labels[run.labels["source"] == "scenario"]
    assert list(scenario["machine_id"]) == ["COMP-02"]
    assert list(scenario["defect"]) == ["stuck"]
    assert scenario["n_points"].iloc[0] >= 48 * 60


def test_duplicates_are_emitted_twice(run: RunOutput) -> None:
    assert run.messages is not None and run.labels is not None
    n_dup = run.messages.duplicated(["machine_id", "emitted_at"]).sum()
    assert n_dup == (run.labels["defect"] == "duplicate").sum() > 0


def test_trajectories_run_to_failure(fleet: FleetConfig) -> None:
    out = generate_trajectories(fleet, seed=9, n=3, types=["pump"], period_s=600)
    assert out.messages is None and out.labels is None
    for _, traj in out.clean.groupby("machine_id"):
        assert traj["health_index"].iloc[0] == 0
        assert traj["health_index"].iloc[-1] > 0.95
        assert traj["rul_hours"].iloc[-1] <= 600 / 3600 + 1e-9
        assert traj["rul_hours"].is_monotonic_decreasing


def test_cli_writes_run_files(tmp_path: Path) -> None:
    # This offline CLI test needs only the fleet, never database credentials.
    out_dir = main(
        [
            "--config",
            str(FLEET_PATH),
            "--seed",
            "11",
            "--days",
            "1",
            "--machines",
            "PUMP-01",
            "--end",
            "2026-12-07 12:00",
            "--out",
            str(tmp_path),
        ]
    )
    for name in ("clean.parquet", "corrupted.parquet", "labels.parquet", "meta.json"):
        assert (out_dir / name).exists()
    import json

    meta = json.loads((out_dir / "meta.json").read_text())
    assert meta["seed"] == 11
    assert meta["end"] == "2026-12-07 12:00:00+00:00"
    assert set(MEASURE_COLS) <= set(pd.read_parquet(out_dir / "corrupted.parquet").columns)
