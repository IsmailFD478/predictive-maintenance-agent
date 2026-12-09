"""Tests d'intégration du jalon 3 : registre MLflow et scorer (stack démarrée)."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import UTC, datetime, timedelta

import psycopg
import pytest
from mlflow import MlflowClient

from common.config import load_fleet_config
from common.settings import get_settings
from ml.anomaly import registry
from ml.anomaly.alarm import AlarmPolicy
from ml.anomaly.model import AnomalyModel
from ml.anomaly.scorer import Scorer
from tests.test_anomaly import _feature_frame

pytestmark = pytest.mark.integration
TEST_MACHINE = "TEST-99"


@pytest.fixture(scope="module", autouse=True)
def tracking() -> None:
    registry.configure(get_settings().mlflow_tracking_uri)


@pytest.fixture
def cleanup_registry() -> Iterator[None]:
    yield
    client = MlflowClient()
    client.delete_registered_model(registry.registered_name(TEST_MACHINE))


def test_registry_versions_and_production_alias(cleanup_registry: None) -> None:
    model = AnomalyModel(TEST_MACHINE, "zscore", AlarmPolicy(smoothing="ewma"))
    model.fit(_feature_frame(600, 0), _feature_frame(300, 1))
    model.drift_reference = {"temperature_c": 18.0}
    v1 = registry.log_and_register(model)
    v2 = registry.log_and_register(model, set_production=False)
    assert int(v2) == int(v1) + 1
    assert registry.production_version(TEST_MACHINE) == v1  # v2 non promue

    loaded = registry.load(TEST_MACHINE)  # alias production
    assert loaded.version == v1
    assert loaded.uri == f"models:/anomaly-{TEST_MACHINE}/{v1}"
    assert loaded.model.calibration is not None and model.calibration is not None
    assert loaded.model.calibration.threshold == pytest.approx(model.calibration.threshold)
    assert loaded.model.drift_reference == {"temperature_c": 18.0}
    explicit = registry.load(TEST_MACHINE, version=v2)
    assert explicit.version == v2


def test_scorer_writes_scores_for_a_machine() -> None:
    settings = get_settings()
    scorer = Scorer(load_fleet_config(settings.fleet_config))
    if registry.production_version("PUMP-01") is None:
        pytest.skip("aucun modèle en production : lancer `make train`")
    before = datetime.now(UTC) - timedelta(seconds=1)
    with psycopg.connect(settings.postgres_dsn) as conn:
        summary = scorer.score_machine(conn, "PUMP-01")
        assert summary is not None and summary["windows"] > 0
        row = conn.execute(
            "SELECT count(*), max(model_version) FROM anomaly_scores "
            "WHERE machine_id = 'PUMP-01' AND scored_at >= %s",
            (before,),
        ).fetchone()
    assert row is not None
    assert row[0] == summary["windows"]
    assert row[1] == summary["version"]
