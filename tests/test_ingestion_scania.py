"""Intégration SCANIA dans la chaîne commune : ingestion, explication, agent, diffusion."""

import json
from datetime import UTC, datetime, time

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.pipeline import make_pipeline

from ingestion import scania_validate as sv
from scania import agent_service as ag
from scania.explain import describe, explain
from scania.workflow import Constraints, run

SENSORS = sv.sensor_names()


def values(**overrides):
    v = dict.fromkeys(SENSORS, 1.0)
    v.update(overrides)
    return v


def msg(vehicle_id=7, time_step=3.2, vals=None, **extra):
    body = {"vehicle_id": vehicle_id, "time_step": time_step, "values": vals or values()}
    body.update(extra)
    return json.dumps(body)


# --- ingestion -------------------------------------------------------------------------


def test_sensor_list_matches_official_header():
    assert len(SENSORS) == 105 and SENSORS[0] == "171_0" and SENSORS[-1] == "397_35"


def test_valid_readout_is_accepted_with_missing_count():
    guard = sv.StepGuard()
    ok, rej = sv.process_readout(sv.topic_for(7), msg(vals=values(**{"171_0": None})), guard)
    assert rej is None and ok.vehicle_id == 7 and ok.missing == 1
    assert list(ok.values) == list(SENSORS)


@pytest.mark.parametrize(
    ("topic", "payload", "reason"),
    [
        ("scania/7/other", msg(), "bad_topic"),
        ("scania/7/readout", "{not json", "malformed_json"),
        ("scania/7/readout", msg(extra_field=1), "schema"),
        ("scania/7/readout", msg(time_step=-1), "schema"),
        ("scania/8/readout", msg(vehicle_id=7), "topic_mismatch"),
        ("scania/7/readout", msg(vals={"171_0": 1.0}), "sensor_schema"),
        ("scania/7/readout", msg(vals=values(**{"171_0": -5.0})), "invalid_value"),
    ],
)
def test_rejections(topic, payload, reason):
    ok, rej = sv.process_readout(topic, payload, sv.StepGuard())
    assert ok is None and rej.reason == reason


def test_time_regression_is_rejected_but_duplicate_step_is_left_to_the_database():
    guard = sv.StepGuard()
    assert sv.process_readout(sv.topic_for(7), msg(time_step=5.0), guard)[1] is None
    assert sv.process_readout(sv.topic_for(7), msg(time_step=5.0), guard)[1] is None
    _, rej = sv.process_readout(sv.topic_for(7), msg(time_step=4.0), guard)
    assert rej.reason == "time_regression"
    # Un autre véhicule a son propre historique.
    assert sv.process_readout(sv.topic_for(9), msg(vehicle_id=9, time_step=1.0), guard)[1] is None


def test_payload_round_trip_turns_nan_into_null():
    raw = sv.readout_payload(7, 2.0, values(**{"171_0": float("nan")}))
    ok, rej = sv.process_readout(sv.topic_for(7), raw, sv.StepGuard())
    assert rej is None and ok.values["171_0"] is None


# --- explication SHAP ------------------------------------------------------------------


@pytest.fixture(scope="module")
def tree_bundle():
    rng = np.random.default_rng(0)
    cols = ["459_9__mean5", "837_0__last", "age"]
    x = pd.DataFrame(rng.normal(size=(300, 3)), columns=cols)
    x.iloc[::7, 0] = np.nan
    y = (x["age"] + 0.5 * x["837_0__last"].fillna(0) > 0).astype(int)
    model = make_pipeline(
        SimpleImputer(keep_empty_features=True), HistGradientBoostingClassifier(max_iter=20)
    )
    return {"model": model.fit(x, y), "columns": cols, "threshold": 0.5}, x


def test_shap_is_exact_and_ranked(tree_bundle):
    bundle, x = tree_bundle
    out = explain(bundle, x.head(4), top=3)
    raw = bundle["model"][-1].decision_function(bundle["model"][:-1].transform(x.head(4)))
    for row, r in zip(out, raw, strict=True):
        total = row["base_value"] + sum(f["contribution"] for f in row["factors"])
        assert total == pytest.approx(r, abs=1e-4)  # 3 colonnes : toutes les contributions
        contribs = [abs(f["contribution"]) for f in row["factors"]]
        assert contribs == sorted(contribs, reverse=True)
    assert out[0]["factors"][0]["feature"] in {"age", "837_0__last", "459_9__mean5"}


def test_explain_skips_non_tree_models():
    from sklearn.dummy import DummyClassifier

    bundle = {"model": DummyClassifier().fit([[0], [1]], [0, 1]), "columns": ["a__last"]}
    assert explain(bundle, pd.DataFrame({"a__last": [1.0]})) is None


def test_feature_labels_never_invent_physical_units():
    assert describe("459_9__mean5")["label"].startswith("histogramme 459, classe 9")
    assert describe("837_0__last")["label"].startswith("compteur 837")
    assert describe("age")["family"] == "age"


# --- agent -----------------------------------------------------------------------------


def prediction(score, threshold=0.6, incomplete=False, explanation=None):
    return {
        "vehicle_id": 1,
        "time_step": 10.0,
        "risk_score": score,
        "risk_within_48_steps": score,
        "threshold": threshold,
        "data_incomplete": incomplete,
        "model_version": "1",
        "explanation": explanation,
    }


def test_agent_diagnoses_and_prioritises_without_inventing_a_cause(tree_bundle):
    bundle, x = tree_bundle
    expl = explain(bundle, x.head(1))[0]
    now = datetime(2026, 12, 21, 7, tzinfo=UTC)
    c = Constraints(
        slots=[{"start": "2026-12-21T09:00:00+01:00", "end": "2026-12-21T10:00:00+01:00"}],
        deadline="2026-12-28T00:00:00+01:00",
        planning_source="WORKSHOP_CALENDAR",
    )
    state = run(prediction(0.95, explanation=expl), c, now)
    d = state["draft"]
    assert state["trace"][1:3] == ["explain_risk", "set_priority"]
    assert d["priority"]["level"] == "HIGH" and d["diagnosis"]["status"] == "SIGNALS_IDENTIFIED"
    assert d["diagnosis"]["root_cause"] == "TO_BE_DETERMINED_BY_TECHNICIAN"
    assert d["plan"]["slot"] is not None and d["status"] == "PENDING_HUMAN_APPROVAL"
    assert run(prediction(0.7), c, now)["draft"]["priority"]["level"] == "NORMAL"
    assert run(prediction(0.7, incomplete=True), c, now)["draft"]["priority"]["level"] == (
        "DATA_REVIEW"
    )
    assert run(prediction(0.1), c, now)["draft"]["priority"]["level"] == "NONE"


def test_workshop_slots_respect_hours_bays_and_now():
    w = ag.Workshop(
        "Europe/Paris", 60, 7, {0: [(time(8), time(10))], 4: [(time(8), time(9))]}, bays=1
    )
    friday_noon = datetime(2026, 12, 18, 11, tzinfo=UTC)  # vendredi, après l'ouverture
    slots = ag.workshop_slots(w, friday_noon, booked=[], horizon_days=3)
    starts = [s["start"] for s in slots]
    assert starts == ["2026-12-21T08:00:00+01:00", "2026-12-21T09:00:00+01:00"]
    booked = [datetime.fromisoformat(starts[0])]
    slots = ag.workshop_slots(w, friday_noon, booked=booked, horizon_days=3)
    assert [s["available"] for s in slots] == [False, True]
    c = ag.constraints(w, friday_noon, [])
    assert Constraints.model_validate(c).planning_source == "WORKSHOP_CALENDAR"


def test_workshop_config_is_valid():
    w = ag.Workshop.load()
    assert w.inspection_minutes > 0 and w.deadline_days > 0 and w.bays >= 1


# --- diffusion -------------------------------------------------------------------------


def test_replay_never_selects_reserved_vehicles(tmp_path, monkeypatch):
    from scania import replay

    protocol = tmp_path / "protocol.json"
    protocol.write_text(json.dumps({"reserved_ids": [1, 2, 3]}))
    monkeypatch.setattr(replay, "PROTOCOL", protocol)
    raw = tmp_path / "raw"
    raw.mkdir()
    pd.DataFrame(
        {"vehicle_id": range(10), "length_of_study_time_step": 1, "in_study_repair": 0}
    ).to_csv(raw / "train_tte.csv", index=False)
    rows = pd.DataFrame(
        [
            {"vehicle_id": v, "time_step": t, **dict.fromkeys(SENSORS, 1.0)}
            for v in range(10)
            for t in (1.0, 2.0)
        ]
    )
    rows.to_csv(raw / "train_operational_readouts.csv", index=False)
    monkeypatch.setattr(replay, "reserved_ids", lambda path=protocol: {1, 2, 3})
    table, vehicles = replay.development_fleet(5, seed=1, exclude={4}, raw=raw)
    ids = {v["vehicle_id"] for v in vehicles}
    assert len(ids) == 5 and not ids & {1, 2, 3, 4}
    assert set(table.vehicle_id) == ids and len(table) == 10


def test_guard_can_be_resynchronised_after_a_reset():
    guard = sv.StepGuard()
    sv.process_readout(sv.topic_for(7), msg(time_step=50.0), guard)
    assert sv.process_readout(sv.topic_for(7), msg(time_step=4.0), guard)[1].reason == (
        "time_regression"
    )
    guard.resync(7, None)  # la base ne contient plus rien pour ce véhicule
    assert sv.process_readout(sv.topic_for(7), msg(time_step=4.0), guard)[1] is None
