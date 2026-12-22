"""LangGraph workflow with human calendar constraints; no step-to-hour conversion.

Steps (deterministic, no LLM): evaluate the risk score against the model threshold,
diagnose with the exact SHAP factors, set a priority, find the first available slot in a
human-made calendar before a human deadline, and prepare a work-order draft that a named
human approver must validate. Component X is anonymised: parts and root cause are left to
the technician; the diagnosis lists the signals behind the score, never an invented cause.
"""

import hashlib
import json
import os
import sqlite3
from contextlib import closing
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import TypedDict

from pydantic import BaseModel, Field, model_validator

# A closed proposal can no longer be approved and releases its workshop slot.
CLOSED_STATUSES = frozenset({"REJECTED", "CANCELLED", "EXPIRED"})
SUPERSEDED_BY = "Système (relevé plus récent)"


class Slot(BaseModel):
    start: datetime
    end: datetime
    available: bool = True

    @model_validator(mode="after")
    def valid(self):
        if self.start.tzinfo is None or self.end.tzinfo is None or self.end <= self.start:
            raise ValueError("Timezone-aware, ordered slot required")
        return self


class Constraints(BaseModel):
    slots: list[Slot] = Field(default_factory=list)
    inspection_minutes: int = Field(default=60, ge=1, le=1440)
    deadline: datetime | None = None
    # Both sources are human-made calendars: a manual entry, or the workshop calendar
    # configured in config/scania/workshop.yaml. The model never sets the deadline.
    planning_source: str = Field(
        default="DEMONSTRATION_MANUAL", pattern="^(DEMONSTRATION_MANUAL|WORKSHOP_CALENDAR)$"
    )

    @model_validator(mode="after")
    def valid(self):
        if self.deadline is not None and self.deadline.tzinfo is None:
            raise ValueError("Timezone-aware manual deadline required")
        return self


class State(TypedDict, total=False):
    prediction: dict
    constraints: Constraints
    now: datetime
    decision: dict
    diagnosis: dict
    priority: dict
    plan: dict
    draft: dict
    trace: list[str]


def decide(state):
    p = state["prediction"]
    # Uncalibrated risk score compared with the threshold of the loaded model (no constant).
    risk = p.get("risk_score", p["risk_within_48_steps"])
    action = (
        "DATA_REVIEW"
        if p["data_incomplete"]
        else ("INSPECTION_REVIEW" if risk >= p["threshold"] else "MONITOR")
    )
    return {
        "decision": {"action": action, "automatic_maintenance_authorized": False},
        "trace": state.get("trace", []) + ["evaluate_risk"],
    }


def diagnose(state):
    """Signals behind the score (exact SHAP factors); no root cause is invented."""
    p = state["prediction"]
    explanation = p.get("explanation")
    if not explanation:
        diagnosis = {"status": "NO_EXPLANATION_AVAILABLE", "factors": [], "families": []}
    else:
        factors = [
            {k: f[k] for k in ("feature", "label", "value", "contribution", "direction")}
            for f in explanation["factors"]
        ]
        diagnosis = {
            "status": "SIGNALS_IDENTIFIED",
            "method": explanation["method"],
            "summary": "; ".join(f"{f['label']} ({f['direction']})" for f in factors[:3]),
            "factors": factors,
            "families": explanation["families"],
            "root_cause": "TO_BE_DETERMINED_BY_TECHNICIAN",
        }
    return {"diagnosis": diagnosis, "trace": state["trace"] + ["explain_risk"]}


# Demonstration convention (not a business rule): share of the distance between the
# threshold and 1 that the score covers.
HIGH_PRIORITY_MARGIN = 0.5


def prioritize(state):
    p = state["prediction"]
    action = state["decision"]["action"]
    risk = p.get("risk_score", p["risk_within_48_steps"])
    threshold = p["threshold"]
    margin = (risk - threshold) / (1 - threshold) if threshold < 1 else 0.0
    if action == "DATA_REVIEW":
        level = "DATA_REVIEW"
    elif action != "INSPECTION_REVIEW":
        level = "NONE"
    else:
        level = "HIGH" if margin >= HIGH_PRIORITY_MARGIN else "NORMAL"
    return {
        "priority": {
            "level": level,
            "margin_over_threshold": round(margin, 4),
            "rule": f"HIGH if (score - threshold) / (1 - threshold) >= {HIGH_PRIORITY_MARGIN}",
        },
        "trace": state["trace"] + ["set_priority"],
    }


def plan(state):
    c = state["constraints"]
    now = state["now"]
    slot = None
    if state["decision"]["action"] == "INSPECTION_REVIEW" and c.deadline:
        for s in sorted(c.slots, key=lambda x: x.start):
            if (
                s.available
                and s.start >= now
                and s.end <= c.deadline
                and (s.end - s.start).total_seconds() >= 60 * c.inspection_minutes
            ):
                slot = {
                    "start": s.start.isoformat(),
                    "end": (s.start + timedelta(minutes=c.inspection_minutes)).isoformat(),
                }
                break
    status = "PROPOSED_MANUAL_CONSTRAINTS" if slot else "HUMAN_SCHEDULING_REQUIRED"
    return {
        "plan": {
            "status": status,
            "slot": slot,
            "source": c.planning_source,
            "deadline_source": "HUMAN_INPUT_NOT_MODEL",
        },
        "trace": state["trace"] + ["find_available_slot"],
    }


def draft(state):
    p = state["prediction"]
    proposal = {
        "vehicle_id": p["vehicle_id"],
        "observation_step": p["time_step"],
        "model_version": p["model_version"],
        "risk_within_48_steps": p["risk_within_48_steps"],
        **(
            {
                "model_name": p["model_name"],
                "risk_score": p["risk_score"],
                "score_type": p["score_type"],
                "threshold": p["threshold"],
            }
            if p.get("model_name")
            else {}
        ),
        "action": state["decision"]["action"],
        "priority": state["priority"],
        "diagnosis": state["diagnosis"],
        "plan": state["plan"],
        "task": "Inspect anonymous Component X; technician determines cause and parts",
        "parts": [],
        "parts_status": "TO_BE_ASSESSED_BY_TECHNICIAN",
        "gmao": "LOCAL_TEST_MOCK",
        "status": "PENDING_HUMAN_APPROVAL",
    }
    return {"draft": proposal, "trace": state["trace"] + ["prepare_work_order"]}


def run(prediction, constraints, now):
    from langgraph.graph import END, START, StateGraph

    graph = StateGraph(State)
    steps = [
        ("assess", decide),
        ("diagnose", diagnose),
        ("prioritize", prioritize),
        ("schedule", plan),
        ("prepare", draft),
    ]
    for name, fn in steps:
        graph.add_node(name, fn)
    graph.add_edge(START, steps[0][0])
    for (a, _), (b, _) in zip(steps, steps[1:], strict=False):
        graph.add_edge(a, b)
    graph.add_edge(steps[-1][0], END)
    return graph.compile().invoke(
        {"prediction": prediction, "constraints": constraints, "now": now, "trace": []}
    )


def inspection_identity(payload):
    """Business identity independent of calendar constraints."""
    if (
        payload.get("action") != "INSPECTION_REVIEW"
        or payload.get("vehicle_id") is None
        or payload.get("observation_step") is None
    ):
        return None
    return (
        payload["vehicle_id"],
        payload["observation_step"],
        payload["action"],
    )


class Store:
    """SQLite mock GMAO, persistent, approval audit and idempotent request keys."""

    def __init__(self, path: Path):
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.connect()) as c, c:
            c.execute(
                "CREATE TABLE IF NOT EXISTS drafts (id TEXT PRIMARY KEY, payload TEXT NOT NULL)"
            )
            c.execute(
                "CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, "
                "draft_id TEXT UNIQUE NOT NULL, approver TEXT NOT NULL, "
                "approved_at TEXT NOT NULL, payload TEXT NOT NULL)"
            )

    def connect(self):
        return sqlite3.connect(self.path, timeout=15)

    def save(self, payload):
        body = json.dumps(payload, sort_keys=True)
        key = hashlib.sha256(body.encode()).hexdigest()
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            self._supersede_older(c, payload)
            identity = inspection_identity(payload)
            if identity is not None:
                candidates = []
                for old_key, old_body in c.execute(
                    "SELECT id, payload FROM drafts ORDER BY rowid"
                ).fetchall():
                    old = json.loads(old_body)
                    if inspection_identity(old) != identity:
                        continue
                    if old.get("status") == "APPROVED":
                        return {"draft_id": old_key, **old}
                    slot = old.get("plan", {}).get("slot")
                    if (
                        old.get("status") == "PENDING_HUMAN_APPROVAL"
                        and slot
                        and datetime.fromisoformat(slot["start"]) > datetime.now(UTC)
                    ):
                        candidates.append((old_key, old))
                if candidates:
                    old_key, old = candidates[0]
                    return {"draft_id": old_key, **old}
            c.execute("INSERT OR IGNORE INTO drafts VALUES (?,?)", (key, body))
            stored = c.execute("SELECT payload FROM drafts WHERE id=?", (key,)).fetchone()[0]
        # Replaying an approved proposal returns its current (approved) state.
        return {"draft_id": key, **json.loads(stored)}

    @staticmethod
    def _supersede_older(c, payload):
        """Close pending inspections made obsolete by a newer readout of the same vehicle.

        `approve` already refuses them: left pending, they would only hold a workshop slot.
        """
        vehicle, step = payload.get("vehicle_id"), payload.get("observation_step")
        if vehicle is None or step is None:
            return
        for key, body in c.execute("SELECT id, payload FROM drafts").fetchall():
            old = json.loads(body)
            if (
                old.get("vehicle_id") == vehicle
                and old.get("status") == "PENDING_HUMAN_APPROVAL"
                and old.get("observation_step") is not None
                and old["observation_step"] < step
            ):
                old.update(status="CANCELLED", closed_by=SUPERSEDED_BY)
                old["closed_at"] = datetime.now(UTC).isoformat()
                c.execute("UPDATE drafts SET payload=? WHERE id=?", (json.dumps(old), key))

    def get(self, key):
        """Current state of a draft and its work order, if one exists (read-only)."""
        with closing(self.connect()) as c, c:
            row = c.execute("SELECT payload FROM drafts WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError(key)
            order = c.execute("SELECT payload FROM orders WHERE draft_id=?", (key,)).fetchone()
        return {
            "draft_id": key,
            "draft": json.loads(row[0]),
            "work_order": json.loads(order[0]) if order else None,
        }

    def all(self, now=None):
        """Current drafts and work orders for registry reconciliation."""
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            for key, body in c.execute("SELECT id, payload FROM drafts").fetchall():
                draft = json.loads(body)
                slot = draft.get("plan", {}).get("slot")
                if (
                    now
                    and draft.get("status") == "PENDING_HUMAN_APPROVAL"
                    and draft.get("action") == "INSPECTION_REVIEW"
                    and slot
                    and datetime.fromisoformat(slot["start"]) <= now
                ):
                    draft["status"] = "EXPIRED"
                    c.execute("UPDATE drafts SET payload=? WHERE id=?", (json.dumps(draft), key))
            keys = [row[0] for row in c.execute("SELECT id FROM drafts ORDER BY rowid")]
        return [self.get(key) for key in keys]

    def _mark_approved(self, c, key, order):
        p = json.loads(c.execute("SELECT payload FROM drafts WHERE id=?", (key,)).fetchone()[0])
        if p.get("status") != "APPROVED":
            p.update(status="APPROVED", order_id=order["id"], approver=order["approver"])
            p["approved_at"] = order["approved_at"]
            c.execute(
                "UPDATE drafts SET payload=? WHERE id=?", (json.dumps(p, sort_keys=True), key)
            )

    def approve(self, key, approver, now, latest_step=None):
        if not approver.strip():
            raise ValueError("Named approver required")
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT payload FROM drafts WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError(key)
            p = json.loads(row[0])
            slot = p["plan"]["slot"]
            existing = c.execute("SELECT payload FROM orders WHERE draft_id=?", (key,)).fetchone()
            if existing:
                order = json.loads(existing[0])
                self._mark_approved(c, key, order)
                return order
            if p.get("status") in CLOSED_STATUSES:
                raise ValueError("Proposal is no longer approvable")
            if latest_step is not None and latest_step > p.get("observation_step", latest_step):
                raise ValueError("Newer vehicle readouts make this proposal obsolete")
            if slot and datetime.fromisoformat(slot["start"]) <= now:
                p["status"] = "EXPIRED"
                c.execute("UPDATE drafts SET payload=? WHERE id=?", (json.dumps(p), key))
                c.commit()
                raise ValueError("Inspection slot has expired")
            if (
                p["action"] != "INSPECTION_REVIEW"
                or not slot
                or datetime.fromisoformat(slot["start"]) <= now
            ):
                raise ValueError("Only inspection proposals with future slot can be approved")
            start = datetime.fromisoformat(slot["start"])
            end = datetime.fromisoformat(slot["end"])
            if end <= start or end <= now:
                raise ValueError("Inspection slot is expired or invalid")
            identity = inspection_identity(p)
            if identity is not None:
                for (other_body,) in c.execute("SELECT payload FROM orders").fetchall():
                    if inspection_identity(json.loads(other_body)) == identity:
                        raise ValueError("Inspection already approved for this observation")
            capacity = int(os.environ.get("SCANIA_WORKSHOP_BAYS", "1"))
            if capacity < 1:
                raise ValueError("Workshop capacity must be positive")
            occupied = 0
            for (payload,) in c.execute("SELECT payload FROM orders").fetchall():
                booked = json.loads(payload).get("plan", {}).get("slot")
                if (
                    booked
                    and start < datetime.fromisoformat(booked["end"])
                    and end > datetime.fromisoformat(booked["start"])
                ):
                    occupied += 1
            if occupied >= capacity:
                raise ValueError("Inspection slot capacity reached")
            order = {
                "id": "MOCK-" + key[:16],
                "draft_id": key,
                "status": "OPEN",
                "approver": approver.strip(),
                "approved_at": now.isoformat(),
                **{k: v for k, v in p.items() if k != "status"},
            }
            # The draft id stays the hash of the proposal as first submitted.
            body = json.dumps(order)
            c.execute(
                "INSERT INTO orders VALUES (?,?,?,?,?)",
                (order["id"], key, approver.strip(), now.isoformat(), body),
            )
            self._mark_approved(c, key, order)
            return order

    def close(self, key, status, actor=None):
        """Close a proposal without order; the first decision is kept with its author and date."""
        if status not in {"REJECTED", "CANCELLED"}:
            raise ValueError("Unsupported closing status")
        with closing(self.connect()) as c, c:
            c.execute("BEGIN IMMEDIATE")
            row = c.execute("SELECT payload FROM drafts WHERE id=?", (key,)).fetchone()
            if not row:
                raise KeyError(key)
            if c.execute("SELECT 1 FROM orders WHERE draft_id=?", (key,)).fetchone():
                raise ValueError("Approved order cannot be closed")
            draft = json.loads(row[0])
            if draft.get("status") in CLOSED_STATUSES:
                if draft["status"] != status:
                    raise ValueError("Proposal already closed")
                return {"draft_id": key, **draft}
            draft["status"] = status
            draft["closed_by"] = actor
            draft["closed_at"] = datetime.now(UTC).isoformat()
            c.execute("UPDATE drafts SET payload=? WHERE id=?", (json.dumps(draft), key))
            return {"draft_id": key, **draft}
