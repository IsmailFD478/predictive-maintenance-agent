"""Read-only consultation of decisions stored in the existing mock GMAO."""

import json
from contextlib import closing

from scania.workflow import Store

STATUSES = {
    "MONITOR",
    "DATA_REVIEW",
    "PENDING_HUMAN_APPROVAL",
    "APPROVED",
    "REJECTED",
    "CANCELLED",
    "EXPIRED",
}

STATUS_SQL = (
    "CASE WHEN o.id IS NOT NULL THEN 'APPROVED' "
    "WHEN json_extract(d.payload, '$.status') IN ('REJECTED','CANCELLED','EXPIRED') "
    "THEN json_extract(d.payload, '$.status') "
    "WHEN json_extract(d.payload, '$.action') = 'MONITOR' THEN 'MONITOR' "
    "WHEN json_extract(d.payload, '$.action') = 'DATA_REVIEW' THEN 'DATA_REVIEW' "
    "ELSE 'PENDING_HUMAN_APPROVAL' END"
)


def list_decisions(
    store: Store,
    vehicle_id: int | None = None,
    status: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict:
    """List persisted decisions without changing their state or rescoring."""

    if vehicle_id is not None and vehicle_id < 0:
        raise ValueError("Invalid vehicle")
    if status is not None and status not in STATUSES:
        raise ValueError("Invalid status")
    if not 1 <= limit <= 100 or offset < 0:
        raise ValueError("Invalid pagination")

    conditions = []
    parameters = []

    if vehicle_id is not None:
        conditions.append("json_extract(d.payload, '$.vehicle_id') = ?")
        parameters.append(vehicle_id)

    if status:
        conditions.append(f"({STATUS_SQL}) = ?")
        parameters.append(status)

    source = " FROM drafts AS d LEFT JOIN orders AS o ON o.draft_id = d.id"
    where = " WHERE " + " AND ".join(conditions) if conditions else ""

    with closing(store.connect()) as conn:
        total = conn.execute(
            "SELECT COUNT(*)" + source + where,
            parameters,
        ).fetchone()[0]

        rows = conn.execute(
            "SELECT d.id, d.payload, o.payload"
            + source
            + where
            + " ORDER BY d.rowid DESC LIMIT ? OFFSET ?",
            [*parameters, limit, offset],
        ).fetchall()

    items = []

    for draft_id, draft_json, order_json in rows:
        draft = json.loads(draft_json)
        order = json.loads(order_json) if order_json else None
        priority = draft.get("priority")

        items.append(
            {
                "draft_id": draft_id,
                "vehicle_id": draft.get("vehicle_id"),
                "observation_step": draft.get("observation_step"),
                "action": draft.get("action"),
                "priority": (priority.get("level") if isinstance(priority, dict) else None),
                "risk_score": draft.get(
                    "risk_score",
                    draft.get("risk_within_48_steps"),
                ),
                "threshold": draft.get("threshold"),
                "score_type": "RISK_SCORE_NOT_PROBABILITY",
                "model_name": draft.get("model_name"),
                "model_version": draft.get("model_version"),
                "status": (
                    "APPROVED"
                    if order
                    else draft.get("status")
                    if draft.get("status") in {"REJECTED", "CANCELLED", "EXPIRED"}
                    else draft.get("action")
                    if draft.get("action") in {"MONITOR", "DATA_REVIEW"}
                    else "PENDING_HUMAN_APPROVAL"
                ),
                "work_order_id": order.get("id") if order else None,
                "approver": order.get("approver") if order else None,
                "slot": (draft.get("plan") or {}).get("slot"),
            }
        )

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "sort": "insertion_order_desc",
        "model_status": "RESEARCH_ONLY",
        "items": items,
    }
