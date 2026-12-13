"""Read-only predictions; token-protected writes to a clearly labelled mock GMAO.

Two distinct rights: SCANIA_WRITE_TOKEN lets the (deterministic) agent create proposals;
SCANIA_APPROVERS ("NAME=sha256(token);NAME2=...") lists the human approvers. The approver
recorded on a work order is the one identified from the token, never a declared name.
"""

import hashlib
import json
import os
import re
import secrets
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

import numpy as np
import pandas as pd
from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from scania.data import features
from scania.train import load_version
from scania.workflow import Constraints, Store, run


class Observation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    time_step: float = Field(ge=0, allow_inf_nan=False)
    values: dict[str, float | None]


class PredictRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    vehicle_id: int = Field(ge=0)
    observations: list[Observation] = Field(min_length=1, max_length=500)


class AgentRequest(PredictRequest):
    constraints: Constraints


class Approval(BaseModel):
    model_config = ConfigDict(extra="forbid")
    # Optional, informative only: must match the approver identified by the token.
    approver: str | None = Field(default=None, min_length=1, max_length=100)


APPROVER = re.compile(r"^[A-Za-z0-9_.-]{1,100}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


def approvers_from_env(raw: str) -> dict[str, str]:
    """Parse SCANIA_APPROVERS into {sha256(token): name}; raise ValueError if malformed."""
    out = {}
    for item in filter(None, (x.strip() for x in raw.split(";"))):
        name, _, digest = item.partition("=")
        name, digest = name.strip(), digest.strip().lower()
        if not APPROVER.match(name) or not SHA256.match(digest) or digest in out:
            raise ValueError("Malformed SCANIA_APPROVERS entry")
        out[digest] = name
    return out


def predict(request, bundle, version):
    rows = [{"time_step": r.time_step, **r.values} for r in request.observations]
    expected = {c.split("__")[0] for c in bundle["columns"] if "__" in c}
    for r in request.observations:
        if set(r.values) != expected:
            raise ValueError("Expected exact anonymous sensor schema")
        if any(v is not None and not np.isfinite(v) for v in r.values.values()):
            raise ValueError("Non finite measurement")
    f = features(pd.DataFrame(rows))
    x = pd.DataFrame([f]).reindex(columns=bundle["columns"])
    p = float(bundle["model"].predict_proba(x)[0, 1])
    last = max(request.observations, key=lambda r: r.time_step)
    missing = sum(v is None for v in last.values.values()) / max(1, len(expected))
    return {
        "vehicle_id": request.vehicle_id,
        "time_step": last.time_step,
        "risk_within_48_steps": p,
        "threshold": bundle["threshold"],
        "model_version": version,
        "status": "RESEARCH_ONLY",
        "data_incomplete": missing > 0.2 or len(rows) < 2,
        "missing_fraction": missing,
        "rul": None,
        "time_unit": "ANONYMIZED_STEP_NOT_HOURS",
    }


def create_app(bundle=None, version=None, db_path=None):
    @asynccontextmanager
    async def lifespan(app):
        if bundle is None:
            s = json.loads(
                Path(
                    os.environ.get("SCANIA_SELECTION", "artifacts/scania/selection.json")
                ).read_text()
            )
            override = os.environ.get("MLFLOW_TRACKING_URI")
            if override:
                s["tracking_uri"] = override
            app.state.bundle = load_version(s)
            app.state.version = s["version"]
        else:
            app.state.bundle = bundle
            app.state.version = version
        app.state.store = Store(
            Path(db_path or os.environ.get("SCANIA_DB", "data/scania-orders.db"))
        )
        yield

    app = FastAPI(title="SCANIA Component X — research prototype", lifespan=lifespan)

    def write_access(x_write_token: str | None = Header(default=None)):
        """Proposal right (agent)."""
        expected = os.environ.get("SCANIA_WRITE_TOKEN", "")
        if not expected:
            raise HTTPException(503, "Writes disabled: configure SCANIA_WRITE_TOKEN")
        if not secrets.compare_digest(x_write_token or "", expected):
            raise HTTPException(403, "Invalid token")

    def approver_access(x_write_token: str | None = Header(default=None)) -> str:
        """Approval right (human): returns the approver identified server-side."""
        try:
            approvers = approvers_from_env(os.environ.get("SCANIA_APPROVERS", ""))
        except ValueError as e:
            raise HTTPException(503, "Approvals disabled: malformed SCANIA_APPROVERS") from e
        if not approvers:
            raise HTTPException(503, "Approvals disabled: configure SCANIA_APPROVERS")
        token = x_write_token or ""
        agent = os.environ.get("SCANIA_WRITE_TOKEN", "")
        if not token or (agent and secrets.compare_digest(token, agent)):
            raise HTTPException(403, "Invalid approver token")
        digest = hashlib.sha256(token.encode()).hexdigest()
        name = next((n for d, n in approvers.items() if secrets.compare_digest(digest, d)), None)
        if name is None:
            raise HTTPException(403, "Invalid approver token")
        return name

    @app.get("/health")
    def health():
        return {"status": "OK", "model_version": app.state.version, "gmao": "LOCAL_TEST_MOCK"}

    @app.post("/predict")
    def prediction(req: PredictRequest):
        try:
            return predict(req, app.state.bundle, app.state.version)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/agent/proposals", dependencies=[Depends(write_access)])
    def proposal(req: AgentRequest):
        p = prediction(req)
        state = run(p, req.constraints, datetime.now(UTC))
        return {
            "proposal": app.state.store.save(state["draft"]),
            "trace": state["trace"],
            "agent_type": "DETERMINISTIC_LANGGRAPH_NO_LLM",
        }

    @app.post("/gmao-mock/drafts/{key}/approve")
    def approve(key: str, body: Approval, approver: str = Depends(approver_access)):
        if body.approver is not None and body.approver.strip() != approver:
            raise HTTPException(403, "Declared approver does not match the token")
        try:
            return app.state.store.approve(key, approver, datetime.now(UTC))
        except KeyError as e:
            raise HTTPException(404, "Unknown draft") from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    return app


app = create_app()
