"""Versionnage des modèles d'anomalie dans MLflow.

- un modèle enregistré par machine : ``anomaly-<machine_id>`` ;
- chaque entraînement crée une nouvelle **version** ;
- l'alias ``production`` désigne la version utilisée par le scorer.

Le scorer charge ``models:/anomaly-PUMP-01@production`` (ou une version explicite,
``models:/anomaly-PUMP-01/3``) : jamais un chemin de fichier en dur.
"""

from __future__ import annotations

import os
import pickle
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import mlflow
import mlflow.pyfunc
import pandas as pd
from mlflow import MlflowClient

from ml.anomaly.model import AnomalyModel

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")
PRODUCTION_ALIAS = "production"
EXPERIMENT = "anomaly-detection"


def registered_name(machine_id: str) -> str:
    return f"anomaly-{machine_id}"


class AnomalyPyfunc(mlflow.pyfunc.PythonModel):
    """Enveloppe MLflow : ``predict`` renvoie score, alerte, sévérité, contributeurs."""

    def load_context(self, context: Any) -> None:
        # Le bundle est produit par ce projet et lu uniquement depuis notre propre registre
        # MLflow (même confiance que le code). MLflow sérialise lui-même ses modèles pyfunc
        # avec cloudpickle : ne jamais pointer ce registre vers des artefacts tiers.
        with open(context.artifacts["bundle"], "rb") as f:
            self.model: AnomalyModel = pickle.load(f)

    def predict(self, context: Any, model_input: pd.DataFrame, params: Any = None) -> pd.DataFrame:
        return self.model.score(model_input)


@dataclass(frozen=True)
class LoadedModel:
    """Modèle chargé depuis le registre, avec sa version."""

    model: AnomalyModel
    version: str
    uri: str


def configure(tracking_uri: str) -> None:
    mlflow.set_tracking_uri(tracking_uri)


def log_and_register(
    model: AnomalyModel,
    metrics: dict[str, float] | None = None,
    set_production: bool = True,
) -> str:
    """Journalise le modèle, crée une version et (par défaut) la passe en production."""
    mlflow.set_experiment(EXPERIMENT)
    name = registered_name(model.machine_id)
    with tempfile.TemporaryDirectory() as tmp, mlflow.start_run(run_name=name) as run:
        mlflow.log_params({k: str(v)[:500] for k, v in model.summary().items()})
        if metrics:
            mlflow.log_metrics(metrics)
        bundle = Path(tmp) / "model.pkl"
        bundle.write_bytes(pickle.dumps(model))
        info = mlflow.pyfunc.log_model(
            name="model",
            python_model=AnomalyPyfunc(),
            artifacts={"bundle": str(bundle)},
            registered_model_name=name,
        )
        version = str(info.registered_model_version)
        mlflow.set_tag("registered_version", version)
        del run
    if set_production:
        MlflowClient().set_registered_model_alias(name, PRODUCTION_ALIAS, version)
    return version


def load(machine_id: str, version: str | None = None) -> LoadedModel:
    """Charge la version ``version`` (défaut : alias production) d'une machine."""
    name = registered_name(machine_id)
    client = MlflowClient()
    if version is None:
        version = client.get_model_version_by_alias(name, PRODUCTION_ALIAS).version
    uri = f"models:/{name}/{version}"
    pyfunc = mlflow.pyfunc.load_model(uri)
    wrapper = pyfunc.unwrap_python_model()
    return LoadedModel(model=wrapper.model, version=str(version), uri=uri)


def production_version(machine_id: str) -> str | None:
    """Version actuellement en production (None si aucune)."""
    try:
        mv = MlflowClient().get_model_version_by_alias(
            registered_name(machine_id), PRODUCTION_ALIAS
        )
    except mlflow.exceptions.MlflowException:
        return None
    return str(mv.version)
