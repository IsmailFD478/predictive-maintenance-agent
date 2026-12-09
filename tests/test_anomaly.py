"""Tests du jalon 3 : indicateurs, logique d'alerte, profil, détecteurs, modèle."""

from __future__ import annotations

import pickle

import numpy as np
import pandas as pd
import pytest

from ml.anomaly.alarm import AlarmPolicy, alarm_events, apply_policy, calibrate
from ml.anomaly.detectors import make_detector
from ml.anomaly.model import AnomalyModel
from ml.anomaly.profile import HealthyProfile
from ml.features.windows import compute_window_features, feature_names
from preprocessing.clean import clean_machine
from tests.test_clean import NOMINAL, make_series

# -- indicateurs ------------------------------------------------------------------------


@pytest.fixture(scope="module")
def cleaned() -> pd.DataFrame:
    return clean_machine(make_series(days=3), NOMINAL).data


def test_windows_only_in_steady_running(cleaned: pd.DataFrame) -> None:
    feats = compute_window_features(cleaned)
    assert not feats.empty
    # machine en marche de 6 h à 22 h : 1re fenêtre valide finit à 7 h 59 (chauffe 1 h +
    # fenêtre 1 h)
    minutes = feats.index.hour * 60 + feats.index.minute
    assert (minutes >= 7 * 60 + 59).all()
    assert (feats.index.hour < 22).all()
    assert (feats.index.minute % 10 == 9).all()
    assert set(feature_names()) <= set(feats.columns)
    assert feats[feature_names()].notna().all().all()
    assert (feats["dq_issue"] == "").all()


def test_windows_flag_stuck_sensor() -> None:
    df = make_series(days=2)
    i0 = 1440 + 9 * 60  # 2e jour, 9 h : vibration figée 3 h
    df.loc[i0 : i0 + 180, ["vibration_rms", "vib_1x", "vib_hf"]] = df.loc[
        i0, ["vibration_rms", "vib_1x", "vib_hf"]
    ].to_numpy()
    feats = compute_window_features(clean_machine(df, NOMINAL).data)
    flagged = feats[feats["dq_issue"].str.contains("vibration_rms:stuck")]
    assert len(flagged) >= 10
    assert flagged["vibration_rms_mean"].isna().all()  # valeurs figées retirées


# -- logique d'alerte ---------------------------------------------------------------------


def _healthy_scores(n: int, seed: int = 0) -> np.ndarray:
    return np.random.default_rng(seed).chisquare(3, n)


@pytest.mark.parametrize("smoothing", ["none", "ewma", "cusum"])
def test_no_alarm_on_healthy_scores(smoothing: str) -> None:
    policy = AlarmPolicy(smoothing=smoothing)  # type: ignore[arg-type]
    cal = calibrate(_healthy_scores(800, 1), policy)
    result = apply_policy(_healthy_scores(800, 2), cal, policy)
    assert result["alarm"].mean() < 0.02


def test_isolated_spike_does_not_alarm() -> None:
    policy = AlarmPolicy(smoothing="none", k_on=3, n_on=4)
    cal = calibrate(_healthy_scores(800, 1), policy)
    scores = np.full(100, 3.0)
    scores[50] = 500.0  # une seule fenêtre aberrante
    assert not apply_policy(scores, cal, policy)["alarm"].any()


def test_brief_burst_is_clipped_before_ewma() -> None:
    """Quelques fenêtres très hautes (fin de chauffe) ne font pas franchir le seuil."""
    healthy = _healthy_scores(800, 1)
    burst = np.concatenate([np.full(50, 3.0), np.full(3, 5000.0), np.full(50, 3.0)])
    clipped = AlarmPolicy(smoothing="ewma", clip_factor=2.0)
    raw = AlarmPolicy(smoothing="ewma", clip_factor=None)
    assert not apply_policy(burst, calibrate(healthy, clipped), clipped)["alarm"].any()
    assert apply_policy(burst, calibrate(healthy, raw), raw)["alarm"].any()


def test_sustained_drift_alarms_with_severity_and_hysteresis() -> None:
    policy = AlarmPolicy(smoothing="ewma")
    cal = calibrate(_healthy_scores(800, 1), policy)
    rising = 3.0 + np.linspace(0, 400, 300)  # dérive progressive
    back = np.full(200, 3.0)  # retour à la normale (réparation)
    result = apply_policy(np.concatenate([rising, back]), cal, policy)
    alarm = result["alarm"].to_numpy()
    assert alarm[:300].any() and alarm[299]
    assert not alarm[-1]
    assert result["severity"].iloc[299] in ("high", "critical")
    events = alarm_events(pd.RangeIndex(len(alarm)), alarm)  # type: ignore[arg-type]
    assert len(events) == 1  # pas de clignotement


def test_nan_windows_are_skipped() -> None:
    policy = AlarmPolicy(smoothing="ewma")
    cal = calibrate(_healthy_scores(800, 1), policy)
    scores = _healthy_scores(500, 3)  # série longue : lissage « chaud » comme en production
    scores[400:420] = np.nan
    result = apply_policy(scores, cal, policy)
    assert result["smoothed"].iloc[400:420].notna().all()  # l'état est conservé
    assert not result["alarm"].iloc[300:].any()


# -- profil, détecteurs, modèle ---------------------------------------------------------------


def _feature_frame(n: int, seed: int, drift: float = 0.0) -> pd.DataFrame:
    """Indicateurs synthétiques ; ``drift`` ajoute une hausse progressive de vib_hf."""
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2026-11-02 08:09", periods=n, freq="10min", tz="UTC")
    data = {name: 1.0 + 0.05 * rng.standard_normal(n) for name in feature_names()}
    current = 12 + 0.5 * rng.standard_normal(n)
    data["current_a_mean"] = current
    data["temperature_c_mean"] = 30 + 2.5 * current + 0.3 * rng.standard_normal(n)
    data["vib_hf_mean"] = data["vib_hf_mean"] + drift * np.linspace(0, 1, n)
    frame = pd.DataFrame(data, index=idx)
    frame["hour_sin"] = np.sin(2 * np.pi * idx.hour / 24)
    frame["hour_cos"] = np.cos(2 * np.pi * idx.hour / 24)
    frame["dq_issue"] = ""
    return frame


def test_profile_removes_load_effect() -> None:
    train = _feature_frame(600, 0)
    profile = HealthyProfile().fit(train)
    z, ok = profile.transform(_feature_frame(200, 1))
    assert ok.all()
    # la température suit le courant : son résidu reste centré, petit
    assert abs(z["temperature_c_mean"].median()) < 0.5
    assert z["temperature_c_mean"].abs().quantile(0.95) < 4


def test_profile_handles_missing_features() -> None:
    profile = HealthyProfile().fit(_feature_frame(600, 0))
    frame = _feature_frame(10, 1)
    frame.loc[frame.index[:5], ["vibration_rms_mean", "vibration_rms_std"]] = np.nan
    frame.loc[frame.index[5:], [c for c in feature_names() if c.startswith("vib")]] = np.nan
    z, ok = profile.transform(frame)
    assert ok[:5].all()  # 2 indicateurs manquants : évaluable
    assert not ok[5:].any()  # trop d'indicateurs manquants
    assert z.iloc[:5]["vibration_rms_mean"].isna().all()


@pytest.mark.parametrize("name", ["zscore", "iforest", "autoencoder"])
def test_detectors_rank_degraded_windows_higher(name: str) -> None:
    profile = HealthyProfile().fit(_feature_frame(600, 0))
    z_train, _ = profile.transform(_feature_frame(600, 0))
    det = make_detector(name, seed=0)
    if name == "autoencoder":
        det.epochs = 60  # type: ignore[attr-defined]
    det.fit(z_train)
    z_ok, _ = profile.transform(_feature_frame(100, 1))
    z_bad, _ = profile.transform(_feature_frame(100, 2, drift=3.0).iloc[-20:])
    ok, bad = det.score(z_ok), det.score(z_bad)
    if name == "iforest":
        # Limite connue : une anomalie portée par un seul indicateur sur 18 est mal isolée
        # (la plupart des arbres ne coupent jamais sur cet indicateur) — d'où sa détection
        # plus faible dans la comparaison multi-graines.
        assert np.median(bad) > np.median(ok)
    else:
        assert np.median(bad) > 2 * np.median(ok)
    contrib = det.contributions(z_bad)
    assert contrib.mean().idxmax() == "vib_hf_mean"


def test_model_end_to_end_and_pickle_roundtrip() -> None:
    model = AnomalyModel("PUMP-01", "zscore", AlarmPolicy(smoothing="ewma"))
    model.fit(_feature_frame(600, 0), _feature_frame(300, 1))
    test = _feature_frame(400, 2)
    ramp = np.concatenate([np.zeros(200), np.linspace(0, 4.0, 200)])  # sain puis dérive
    test["vib_hf_mean"] = test["vib_hf_mean"] + ramp
    result = model.score(test)
    assert {"score", "smoothed", "alarm", "severity", "threshold", "top_contributors"} <= set(
        result.columns
    )
    assert not result["alarm"].iloc[:200].any()
    assert result["alarm"].iloc[-1]
    top = result["top_contributors"].iloc[-1]
    assert top[0]["feature"] == "vib_hf_mean" and top[0]["share"] > 0.5
    clone = pickle.loads(pickle.dumps(model))  # aller-retour de notre propre objet
    pd.testing.assert_frame_equal(
        clone.score(test).drop(columns="top_contributors"),
        result.drop(columns="top_contributors"),
    )
