"""Tests du prétraitement sur des séries construites à la main (défauts connus)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from preprocessing.clean import (
    DRIFT,
    MISSING,
    OK,
    OUT_OF_BOUNDS,
    SPIKE,
    STUCK,
    CleaningConfig,
    clean_machine,
    detect_spikes,
    detect_stuck,
    interpolate_short_gaps,
)

NOMINAL = {"vibration_rms": 2.0, "temperature_c": 60.0, "current_a": 12.0, "rpm": 1480.0}
START = pd.Timestamp("2026-11-02", tz="UTC")  # un lundi


def make_series(days: float = 14, seed: int = 0) -> pd.DataFrame:
    """Machine qui tourne de 6 h à 22 h, s'arrête la nuit (température → 20 °C)."""
    rng = np.random.default_rng(seed)
    times = pd.date_range(START, periods=int(days * 1440), freq="1min")
    running = (times.hour >= 6) & (times.hour < 22)
    n = len(times)
    noise = rng.standard_normal((6, n))
    return pd.DataFrame(
        {
            "time": times,
            "vibration_rms": np.where(running, 2.0 + 0.05 * noise[0], 0.03 + 0.005 * noise[0]),
            "vib_1x": np.where(running, 1.2 + 0.03 * noise[1], 0.02 + 0.003 * np.abs(noise[1])),
            "vib_hf": np.where(running, 0.7 + 0.02 * noise[2], 0.02 + 0.003 * np.abs(noise[2])),
            "temperature_c": np.where(running, 60 + 0.3 * noise[3], 20 + 0.3 * noise[3]),
            "current_a": np.where(running, 12 + 0.1 * noise[4], np.abs(0.05 * noise[4])),
            "rpm": np.where(running, 1480 + 3 * noise[5], 0.0),
        }
    )


def test_detect_stuck_ignores_zeros() -> None:
    x = np.array([1.0, 2.0] + [3.3] * 20 + [4.0] + [0.0] * 30)
    flags = detect_stuck(x, 15)
    assert flags[2:22].all()
    assert not flags[:2].any()
    assert not flags[22:].any()


def test_detect_spikes_on_noisy_signal() -> None:
    rng = np.random.default_rng(1)
    x = 10 + 0.1 * rng.standard_normal(2000)
    x[[300, 1200]] += [3.0, -2.0]
    flags = detect_spikes(x, 5, 4.0, floor=0.01)
    assert flags[300] and flags[1200]
    assert flags.sum() <= 4  # quasi aucune fausse alerte


def test_detect_spikes_keeps_steps() -> None:
    x = np.concatenate([np.zeros(100), np.full(100, 1480.0)])
    assert not detect_spikes(x, 5, 4.0, floor=30.0).any()


def test_interpolate_only_short_gaps() -> None:
    x = np.arange(30, dtype=float)
    x[5:8] = np.nan  # 3 points → interpolés
    x[15:25] = np.nan  # 10 points → laissés vides
    out, imputed = interpolate_short_gaps(x, 5)
    np.testing.assert_allclose(out[5:8], [5, 6, 7])
    assert imputed[5:8].all()
    assert np.isnan(out[15:25]).all()
    assert not imputed[15:25].any()


def test_clean_machine_flags_known_defects() -> None:
    df = make_series(days=3)
    base = df.copy()
    i_spike = 600  # 10:00, en marche
    df.loc[i_spike, "temperature_c"] += 25
    df.loc[1000:1029, "current_a"] = df.loc[1000, "current_a"]  # figé 30 min
    df = df.drop(index=range(1500, 1503))  # 3 messages perdus
    df.loc[2000, "rpm"] = np.nan  # valeur retirée par l'ingestion
    oob = pd.DataFrame(
        {"rpm": [True]}, index=pd.DatetimeIndex([base.loc[2000, "time"]], name="time")
    )

    result = clean_machine(df, NOMINAL, out_of_bounds=oob).data
    assert result["temperature_c_flag"].iloc[i_spike] == SPIKE
    assert result["temperature_c_imputed"].iloc[i_spike]
    assert result["temperature_c"].iloc[i_spike] == pytest.approx(
        base["temperature_c"].iloc[i_spike], abs=1.5
    )
    assert (result["current_a_flag"].iloc[1000:1030] == STUCK).all()
    assert (result["current_a_flag"].iloc[1500:1503] == MISSING).all()
    assert result["current_a_imputed"].iloc[1500:1503].all()
    assert result["rpm_flag"].iloc[2000] == OUT_OF_BOUNDS
    # peu de fausses alertes ailleurs
    assert (result["vibration_rms_flag"] == OK).mean() > 0.995


def test_calibration_drift_detected_and_corrected() -> None:
    df = make_series(days=14)
    truth = df["temperature_c"].to_numpy().copy()
    i0 = 8 * 1440  # dérive à partir du 9e jour, rampe de 2 jours vers +5 °C
    k = np.arange(len(df) - i0)
    df.loc[i0:, "temperature_c"] += 5.0 * np.minimum(k / (2 * 1440), 1.0)

    result = clean_machine(df, NOMINAL, CleaningConfig()).data
    flags = result["temperature_c_flag"].to_numpy()
    assert (flags[: 7 * 1440] != DRIFT).all()  # pas de fausse dérive au début
    assert (flags[-2 * 1440 :] == DRIFT).mean() > 0.95
    err = np.abs(result["temperature_c"].to_numpy()[-1440:] - truth[-1440:])
    assert np.nanmean(err) < 0.5  # décalage de 5 °C corrigé à mieux que 0,5 °C


def test_degradation_during_operation_is_not_drift() -> None:
    """Un échauffement qui n'existe qu'en marche (usure) ne doit pas être pris pour une dérive."""
    df = make_series(days=14)
    running = df["rpm"] > 0
    ramp = np.clip((np.arange(len(df)) - 7 * 1440) / (7 * 1440), 0, 1)
    df.loc[running, "temperature_c"] += 15 * ramp[running.to_numpy()]
    result = clean_machine(df, NOMINAL).data
    assert (result["temperature_c_flag"] == DRIFT).sum() == 0
