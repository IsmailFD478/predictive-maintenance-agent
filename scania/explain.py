"""Explication SHAP exacte du score de risque C1 (aucun réentraînement).

Le modèle est un pipeline ``SimpleImputer`` → ``HistGradientBoostingClassifier``.
``shap.TreeExplainer`` calcule les contributions exactes de chaque caractéristique au
score **brut** (log-odds) ; leur somme plus la valeur de base redonne exactement ce score
(contrôlé à chaque appel). Les contributions sont additives en log-odds, pas en score.

Traduction « métier » honnête : les capteurs SCANIA sont anonymisés. On nomme donc la
famille et la classe du capteur, et le calcul utilisé (dernière valeur, moyenne, pente ou
manques sur les 5 derniers relevés), sans inventer de grandeur physique.
"""

from __future__ import annotations

from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd

ADDITIVITY_TOLERANCE = 1e-6
STATS = {
    "last": "dernière valeur",
    "mean5": "moyenne des 5 derniers relevés",
    "slope5": "pente sur les 5 derniers relevés",
    "missing5": "valeurs manquantes sur les 5 derniers relevés",
}
GLOBAL = {
    "age": "âge du véhicule (pas de temps anonymisés)",
    "history_count": "nombre de relevés disponibles",
}


def describe(column: str) -> dict[str, str]:
    """Famille, capteur et libellé lisible d'une caractéristique de C1."""
    if column in GLOBAL:
        return {"family": column, "sensor": column, "label": GLOBAL[column]}
    sensor, _, stat = column.partition("__")
    family, _, index = sensor.partition("_")
    kind = f"compteur {family}" if index == "0" else f"histogramme {family}, classe {index}"
    return {
        "family": family,
        "sensor": sensor,
        "label": f"{kind} ({sensor}) : {STATS.get(stat, stat)}",
    }


def supports(bundle: dict) -> bool:
    """Vrai si le dernier maillon du modèle est un arbre de gradient boosting explicable."""
    from sklearn.ensemble import HistGradientBoostingClassifier

    model = bundle["model"]
    last = model.steps[-1][1] if hasattr(model, "steps") else model
    return isinstance(last, HistGradientBoostingClassifier)


@lru_cache(maxsize=4)
def _explainer(model_id: int, model: Any) -> Any:
    import shap

    return shap.TreeExplainer(model)


def explain(bundle: dict, x: pd.DataFrame, top: int = 5) -> list[dict[str, Any]] | None:
    """Explique chaque ligne de ``x`` (colonnes = ``bundle['columns']``).

    Returns:
        Pour chaque ligne : valeur de base, score brut, principaux facteurs signés et
        contributions agrégées par famille de capteurs ; ``None`` si le modèle n'est pas
        un arbre explicable (modèle de test, par exemple).
    """
    if not supports(bundle):
        return None
    pipeline = bundle["model"]
    estimator = pipeline.steps[-1][1]
    transformed = pipeline[:-1].transform(x) if len(pipeline.steps) > 1 else x.to_numpy()
    explainer = _explainer(id(estimator), estimator)
    values = np.asarray(explainer.shap_values(transformed), dtype=float)
    base = float(np.ravel(explainer.expected_value)[0])
    raw = np.asarray(estimator.decision_function(transformed), dtype=float)
    gap = float(np.max(np.abs(values.sum(axis=1) + base - raw)))
    if gap > ADDITIVITY_TOLERANCE:
        raise ValueError(f"SHAP additivity check failed ({gap:.2e})")
    columns = list(bundle["columns"])
    meta = [describe(c) for c in columns]
    out = []
    for i in range(values.shape[0]):
        row = values[i]
        order = np.argsort(-np.abs(row))[:top]
        factors = [
            {
                "feature": columns[j],
                **meta[j],
                "value": None if pd.isna(x.iloc[i, j]) else float(x.iloc[i, j]),
                "contribution": round(float(row[j]), 6),
                "direction": "augmente le risque" if row[j] > 0 else "diminue le risque",
            }
            for j in order
        ]
        families: dict[str, float] = {}
        for j, m in enumerate(meta):
            families[m["family"]] = families.get(m["family"], 0.0) + float(row[j])
        ranked = sorted(families.items(), key=lambda kv: -abs(kv[1]))[:top]
        out.append(
            {
                "method": "SHAP TreeExplainer (exact, log-odds)",
                "base_value": round(base, 6),
                "raw_score": round(float(raw[i]), 6),
                "factors": factors,
                "families": [{"family": f, "contribution": round(v, 6)} for f, v in ranked],
            }
        )
    return out
