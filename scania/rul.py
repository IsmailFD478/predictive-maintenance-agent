"""Optional survival estimate from the second chronological reading."""

import hashlib
import io
import json
import logging
import os
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from scania.data import features

TITLE = "Temps estimé avant réparation — pas anonymisés — RESEARCH_ONLY"


def load():
    root = os.getenv("SCANIA_RUL_DIR")
    if not root:
        return None
    try:
        directory = Path(root)
        metadata = (directory / "metadata.json").read_bytes()
        if hashlib.sha256(metadata).hexdigest() != os.environ["SCANIA_RUL_META_SHA256"]:
            raise ValueError("Metadata integrity")
        meta = json.loads(metadata)
        raw = (directory / "model.joblib").read_bytes()
        if (
            meta["status"] != "RESEARCH_ONLY"
            or hashlib.sha256(raw).hexdigest() != meta["model_sha256"]
        ):
            raise ValueError("Model integrity")
        model = joblib.load(io.BytesIO(raw))
        if list(model.feature_names_in_) != meta["columns"]:
            raise ValueError("Model columns")
        return model, meta["horizons"]
    except Exception:
        logging.getLogger(__name__).warning("RUL unavailable: check selection and environment")
        return None


def quantiles(curve, limit):
    values = {}
    for p in (25, 50, 75):
        hits = curve.x[(curve.x <= limit) & (curve.y <= 1 - p / 100)]
        values[f"q{p}"] = float(hits[0]) if len(hits) else None
    return values


def estimate(observations, loaded):
    info = {"title": TITLE, "status": "RESEARCH_ONLY", "unit": "ANONYMIZED_STEP"}
    if loaded is None:
        return {**info, "available": False, "reason": "Modèle RUL indisponible."}
    if len(observations) < 2:
        return {**info, "available": False, "reason": "Deux relevés initiaux sont nécessaires."}
    model, horizons = loaded
    prefix = sorted(observations, key=lambda r: r.time_step)[:2]
    expected = {c.removesuffix("__last") for c in model.feature_names_in_ if c != "age"}
    if any(set(r.values) != expected for r in prefix):
        raise ValueError("Unexpected sensor schema")
    row = features(pd.DataFrame([{"time_step": r.time_step, **r.values} for r in prefix]))
    frame = pd.DataFrame([row], columns=model.feature_names_in_)
    curve = model.predict_survival_function(frame)[0]
    survival = curve(horizons)
    if not np.isfinite(survival).all():
        raise ValueError("Invalid survival")
    return {
        **info,
        "available": True,
        "origin": row["age"],
        "survival": [
            {"steps": t, "probability": float(s)} for t, s in zip(horizons, survival, strict=True)
        ],
        "quantiles": quantiles(curve, max(horizons)),
        "null_reason": f"Quantile non atteint sur les {max(horizons)} pas estimables.",
    }
