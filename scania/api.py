"""Read-only predictions; token-protected writes to a clearly labelled mock GMAO.

The model is chosen by a selection file (SCANIA_SELECTION): V1 by default
(artifacts/scania/selection.json), or the final C1 candidate
(config/scania/selection-c1-final.json). Loading checks the registry name, version and run,
the SHA-256 of the downloaded file when the selection gives one (mandatory for C1), the
threshold and the column count; any mismatch stops the start-up, with no fallback to another
model. Rollback = point SCANIA_SELECTION back to the V1 selection and restart. The output is
an uncalibrated risk score, never a probability.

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
from typing import Literal

import numpy as np
import pandas as pd
import psycopg
from fastapi import Depends, FastAPI, Header, HTTPException, Query, Response
from fastapi.responses import FileResponse, HTMLResponse
from pydantic import BaseModel, ConfigDict, Field

from common.settings import get_settings
from scania import rul
from scania.data import features
from scania.decision_center import list_decisions
from scania.explain import explain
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


STATIC = Path(__file__).resolve().parent / "static"
DRAFT_KEY = re.compile(r"^[0-9a-f]{64}$")
UI_HEADERS = {
    "Content-Security-Policy": "default-src 'self'; script-src 'self'; style-src 'self'; "
    "img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; "
    "frame-ancestors 'none'",
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",
}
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


SCORE_TYPE = "RISK_SCORE_NOT_PROBABILITY"


class ModelLoadError(RuntimeError):
    """The selected model cannot be loaded exactly as selected."""


def file_sha256(path: Path) -> str:
    with Path(path).open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def load_selected(s: dict, tmp_dir: str | None = None) -> tuple[dict, dict]:
    """Load the model named by a selection, with explicit checks; raise ModelLoadError."""
    import tempfile

    import joblib
    import mlflow
    from mlflow import MlflowClient
    from mlflow.exceptions import MlflowException

    missing = {"name", "version", "run_id", "artifact_path", "tracking_uri"} - set(s)
    if missing:
        raise ModelLoadError(f"Selection incomplete: {sorted(missing)}")
    if s.get("status") != "RESEARCH_ONLY" or s.get("alias") not in (None, ""):
        raise ModelLoadError("Selection must be RESEARCH_ONLY and without alias")
    name, number = s["name"], str(s["version"])
    try:
        v = MlflowClient(tracking_uri=s["tracking_uri"]).get_model_version(name, number)
    except MlflowException as e:
        raise ModelLoadError(f"Registry version not found: {name} v{number}") from e
    if v.run_id != s["run_id"]:
        raise ModelLoadError("Registry run differs from the selection")
    expected = s.get("model_sha256") or s.get("import_verified_sha256")
    if "model_sha256" in s and not expected:
        raise ModelLoadError("Selection declares an empty SHA-256")
    tagged = v.tags.get("model_sha256")
    if expected and tagged and tagged != expected:
        raise ModelLoadError("Registry version tag differs from the selection SHA-256")
    with tempfile.TemporaryDirectory(dir=tmp_dir) as tmp:
        try:
            path = mlflow.artifacts.download_artifacts(
                run_id=s["run_id"],
                artifact_path=s["artifact_path"],
                dst_path=tmp,
                tracking_uri=s["tracking_uri"],
            )
        except MlflowException as e:
            raise ModelLoadError("Model artifact not found in the registry run") from e
        digest = file_sha256(path)
        if expected and digest != expected:
            raise ModelLoadError("Downloaded model SHA-256 differs from the selection")
        bundle = joblib.load(path)
    if not isinstance(bundle, dict) or not {"model", "columns", "threshold"} <= set(bundle):
        raise ModelLoadError("Unexpected model bundle")
    if "threshold" in s and float(bundle["threshold"]) != float(s["threshold"]):
        raise ModelLoadError("Bundle threshold differs from the selection")
    if "n_columns" in s and len(bundle["columns"]) != int(s["n_columns"]):
        raise ModelLoadError("Bundle columns differ from the selection")
    info = {
        "model_name": name,
        "model_version": number,
        "run_id": s["run_id"],
        "model_sha256": digest,
        "sha256_verified": bool(expected),
    }
    return bundle, info


def predict(request, bundle, version, name=None):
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
    explanation = explain(bundle, x)
    threshold = float(bundle["threshold"])
    last = max(request.observations, key=lambda r: r.time_step)
    missing = sum(v is None for v in last.values.values()) / max(1, len(expected))
    return {
        "vehicle_id": request.vehicle_id,
        "time_step": last.time_step,
        "risk_score": p,
        "score_type": SCORE_TYPE,
        "threshold": threshold,
        "alert": p >= threshold,
        # Kept for existing clients; same uncalibrated score as risk_score.
        "risk_within_48_steps": p,
        "model_name": name,
        "model_version": version,
        "status": "RESEARCH_ONLY",
        "data_incomplete": missing > 0.2 or len(rows) < 2,
        "missing_fraction": missing,
        "rul": None,
        # Exact SHAP factors of the raw score (log-odds); None for non-tree test models.
        "explanation": explanation[0] if explanation else None,
        "time_unit": "ANONYMIZED_STEP_NOT_HOURS",
    }


def create_app(bundle=None, version=None, db_path=None, demo_dir=None):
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
            app.state.bundle, app.state.info = load_selected(s)
            app.state.version = app.state.info["model_version"]
        else:
            app.state.bundle = bundle
            app.state.version = version
            app.state.info = {"model_name": None, "model_version": version}
        app.state.store = Store(
            Path(db_path or os.environ.get("SCANIA_DB", "data/scania-orders.db"))
        )
        app.state.demo = Path(
            demo_dir or os.environ.get("SCANIA_DEMO_DIR", "data/processed/scania-demo")
        )
        app.state.rul = rul.load()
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
        return {
            "status": "OK",
            **app.state.info,
            "threshold": float(app.state.bundle["threshold"]),
            "score_type": SCORE_TYPE,
            "model_status": "RESEARCH_ONLY",
            "gmao": "LOCAL_TEST_MOCK",
        }

    @app.post("/rul")
    def remaining(req: PredictRequest):
        try:
            return rul.estimate(req.observations, app.state.rul)
        except ValueError as e:
            raise HTTPException(422, str(e)) from e

    @app.post("/predict")
    def prediction(req: PredictRequest):
        try:
            return predict(req, app.state.bundle, app.state.version, app.state.info["model_name"])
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

    @app.get("/gmao-mock/drafts", dependencies=[Depends(write_access)])
    def all_drafts():
        return {"items": app.state.store.all(datetime.now(UTC))}

    @app.get("/gmao-mock/drafts/{key}")
    def draft_status(key: str, x_write_token: str | None = Header(default=None)):
        """Read-only status of a draft and of its work order (None before approval)."""
        token = x_write_token or ""
        agent = os.environ.get("SCANIA_WRITE_TOKEN", "")
        if not (agent and secrets.compare_digest(token, agent)):
            approver_access(token)
        if not DRAFT_KEY.match(key):
            raise HTTPException(404, "Unknown draft")
        try:
            return app.state.store.get(key)
        except KeyError as e:
            raise HTTPException(404, "Unknown draft") from e

    def demo_manifest():
        path = app.state.demo / "manifest.json"
        if not path.exists():
            return {"vehicles": [], "notice": None}
        return json.loads(path.read_text())

    @app.get("/demo/vehicles")
    def demo_vehicles():
        """Frozen demonstration set (development vehicles used for training)."""
        m = demo_manifest()
        return {
            "notice": m.get("notice"),
            "purpose": m.get("purpose"),
            "time_unit": m.get("time_unit"),
            "vehicles": m.get("vehicles", []),
        }

    @app.get("/demo/vehicles/{vehicle_id}")
    def demo_payload(vehicle_id: int):
        known = {v["vehicle_id"]: v for v in demo_manifest().get("vehicles", [])}
        if vehicle_id not in known:
            raise HTTPException(404, "Not a demonstration vehicle")
        path = app.state.demo / "vehicles" / f"{vehicle_id}.json"
        if file_sha256(path) != known[vehicle_id]["payload_sha256"]:
            raise HTTPException(500, "Demonstration payload differs from its manifest")
        return json.loads(path.read_text())

    @app.get("/fleet/vehicles")
    def fleet_vehicles(
        search: str = Query(default="", max_length=30),
        limit: int = Query(default=100, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        """Operational fleet from TimescaleDB, including development vehicles outside the demo."""
        try:
            with psycopg.connect(get_settings().postgres_dsn) as conn:
                rows = conn.execute(
                    "SELECT f.*, s.risk_score, s.threshold, s.alert, s.data_incomplete FROM ("
                    "SELECT v.vehicle_id, count(r.time_step), min(r.time_step), max(r.time_step) "
                    "FROM scania_vehicles v LEFT JOIN scania_readouts r USING (vehicle_id) "
                    "WHERE CAST(v.vehicle_id AS TEXT) LIKE %s "
                    "GROUP BY v.vehicle_id ORDER BY v.vehicle_id LIMIT %s OFFSET %s) f "
                    "LEFT JOIN LATERAL (SELECT risk_score, threshold, alert, data_incomplete "
                    "FROM scania_risk WHERE vehicle_id = f.vehicle_id "
                    "ORDER BY time_step DESC, scored_at DESC LIMIT 1) s ON true "
                    "ORDER BY f.vehicle_id",
                    (f"%{search}%", limit, offset),
                ).fetchall()
        except (psycopg.Error, ValueError) as exc:
            raise HTTPException(503, "Operational fleet unavailable") from exc
        return {
            "vehicles": [
                {
                    "vehicle_id": vid,
                    "readouts": count,
                    "first_time_step": first,
                    "last_time_step": last,
                    "risk_score": score,
                    "threshold": threshold,
                    "alert": alert,
                    "data_incomplete": incomplete,
                    "source": "operational",
                }
                for vid, count, first, last, score, threshold, alert, incomplete in rows
            ],
            "limit": limit,
            "offset": offset,
        }

    @app.get("/fleet/vehicles/{vehicle_id}")
    def fleet_vehicle(vehicle_id: int):
        try:
            with psycopg.connect(get_settings().postgres_dsn) as conn:
                rows = conn.execute(
                    "SELECT time_step, sensor_values FROM scania_readouts "
                    "WHERE vehicle_id = %s ORDER BY time_step DESC LIMIT 500",
                    (vehicle_id,),
                ).fetchall()
                risk = conn.execute(
                    "SELECT time_step, risk_score, threshold, alert, factors, model_name, "
                    "model_version, scored_at, data_incomplete FROM scania_risk "
                    "WHERE vehicle_id = %s "
                    "ORDER BY time_step DESC, scored_at DESC LIMIT 1",
                    (vehicle_id,),
                ).fetchone()
                scores = conn.execute(
                    "SELECT * FROM (SELECT DISTINCT ON (time_step) time_step, risk_score, "
                    "threshold, alert FROM scania_risk WHERE vehicle_id = %s "
                    "ORDER BY time_step DESC, scored_at DESC LIMIT 500) h ORDER BY time_step",
                    (vehicle_id,),
                ).fetchall()
        except (psycopg.Error, ValueError) as exc:
            raise HTTPException(503, "Operational fleet unavailable") from exc
        if not rows:
            raise HTTPException(404, "Vehicle has no ingested readouts")
        return {
            "vehicle_id": vehicle_id,
            "observations": [
                {"time_step": step, "values": values} for step, values in reversed(rows)
            ],
            "latest_score": dict(
                zip(
                    (
                        "time_step",
                        "risk_score",
                        "threshold",
                        "alert",
                        "factors",
                        "model_name",
                        "model_version",
                        "scored_at",
                        "data_incomplete",
                    ),
                    risk,
                    strict=True,
                )
            )
            if risk
            else None,
            "score_history": [
                {"time_step": step, "risk_score": score, "threshold": threshold, "alert": alert}
                for step, score, threshold, alert in scores
            ],
        }

    @app.get(
        "/decision-center/decisions",
        dependencies=[Depends(approver_access)],
    )
    def decision_history(
        response: Response,
        vehicle_id: int | None = Query(default=None, ge=0),
        status: Literal[
            "MONITOR",
            "DATA_REVIEW",
            "PENDING_HUMAN_APPROVAL",
            "APPROVED",
            "REJECTED",
            "CANCELLED",
            "EXPIRED",
        ]
        | None = None,
        limit: int = Query(default=50, ge=1, le=100),
        offset: int = Query(default=0, ge=0),
    ):
        response.headers["Cache-Control"] = "no-store"
        return list_decisions(app.state.store, vehicle_id, status, limit, offset)

    @app.get(
        "/decision-center/decisions/{key}",
        dependencies=[Depends(approver_access)],
    )
    def decision_details(key: str, response: Response):
        response.headers["Cache-Control"] = "no-store"
        if not DRAFT_KEY.match(key):
            raise HTTPException(404, "Unknown decision")
        try:
            return app.state.store.get(key)
        except KeyError as exc:
            raise HTTPException(404, "Unknown decision") from exc

    @app.get("/decision-center", response_class=HTMLResponse)
    def decision_center_ui():
        return ui()

    @app.get("/decision-center/app.js")
    def decision_center_js():
        return FileResponse(
            STATIC / "decision_center.js", media_type="text/javascript", headers=UI_HEADERS
        )

    @app.get("/decision-center/style.css")
    def decision_center_css():
        return FileResponse(
            STATIC / "decision_center.css", media_type="text/css", headers=UI_HEADERS
        )

    @app.get("/decision-center/unified.css")
    def decision_center_unified_css():
        return FileResponse(
            STATIC / "decision_center_unified.css", media_type="text/css", headers=UI_HEADERS
        )

    @app.get("/decision-center/unified.js")
    def decision_center_unified_js():
        return FileResponse(
            STATIC / "decision_center_unified.js", media_type="text/javascript", headers=UI_HEADERS
        )

    @app.get("/ui", response_class=HTMLResponse)
    def ui():
        return FileResponse(STATIC / "ui.html", media_type="text/html", headers=UI_HEADERS)

    @app.get("/ui/app.js")
    def ui_js():
        return FileResponse(STATIC / "app.js", media_type="text/javascript", headers=UI_HEADERS)

    @app.get("/ui/style.css")
    def ui_css():
        return FileResponse(STATIC / "style.css", media_type="text/css", headers=UI_HEADERS)

    @app.get("/ui/brand.png")
    def ui_brand():
        return FileResponse(STATIC / "brand.png", media_type="image/png", headers=UI_HEADERS)

    @app.get("/ui/brand-shield.png")
    def ui_brand_shield():
        return FileResponse(STATIC / "brand-shield.png", media_type="image/png", headers=UI_HEADERS)

    @app.get("/ui/brand-wordmark.png")
    def ui_brand_wordmark():
        return FileResponse(
            STATIC / "brand-wordmark.png", media_type="image/png", headers=UI_HEADERS
        )

    @app.post("/gmao-mock/drafts/{key}/approve")
    def approve(key: str, body: Approval, approver: str = Depends(approver_access)):
        if body.approver is not None and body.approver.strip() != approver:
            raise HTTPException(403, "Declared approver does not match the token")
        try:
            latest_step = None
            if os.environ.get("POSTGRES_PASSWORD"):
                draft = app.state.store.get(key)["draft"]
                with psycopg.connect(get_settings().postgres_dsn) as conn:
                    latest_step = conn.execute(
                        "SELECT max(time_step) FROM scania_readouts WHERE vehicle_id=%s",
                        (draft["vehicle_id"],),
                    ).fetchone()[0]
            return app.state.store.approve(key, approver, datetime.now(UTC), latest_step)
        except KeyError as e:
            raise HTTPException(404, "Unknown draft") from e
        except psycopg.Error as e:
            raise HTTPException(503, "Vehicle state unavailable") from e
        except ValueError as e:
            raise HTTPException(409, str(e)) from e

    @app.post("/gmao-mock/drafts/{key}/reject")
    def reject(key: str, approver: str = Depends(approver_access)):
        try:
            return app.state.store.close(key, "REJECTED", approver)
        except KeyError as exc:
            raise HTTPException(404, "Unknown draft") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    @app.post("/gmao-mock/drafts/{key}/cancel", dependencies=[Depends(write_access)])
    def cancel(key: str):
        try:
            return app.state.store.close(key, "CANCELLED", "AGENT")
        except KeyError as exc:
            raise HTTPException(404, "Unknown draft") from exc
        except ValueError as exc:
            raise HTTPException(409, str(exc)) from exc

    return app


app = create_app()
