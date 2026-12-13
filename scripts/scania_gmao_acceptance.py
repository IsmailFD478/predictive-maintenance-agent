"""Acceptance of the agent -> proposal -> human approval -> mock work order path.

Runs against an *isolated* Docker API (own volume and SQLite file) with throw-away
tokens read from a file kept outside the repository (SCANIA_WRITE_TOKEN: agent proposal
right; SCANIA_APPROVER_TOKEN: human approver listed by hash in SCANIA_APPROVERS); tokens
are never printed or saved. Demonstration histories come from validation_operational_readouts.csv
(no labels, no test, no holdout). This checks the workflow's safeguards only: it says
nothing about model quality (the model stays RESEARCH_ONLY).
"""

from __future__ import annotations

import argparse
import json
import subprocess
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pandas as pd

APPROVER = "DEMO_APPROVER"
COUNT_SQL = (
    "import sqlite3,json,sys;c=sqlite3.connect(sys.argv[1]);"
    "print(json.dumps({t:c.execute(f'select count(*) from {t}').fetchone()[0]"
    " for t in ('drafts','orders')}))"
)


def call(base, method, path, body=None, token=None):
    headers = {"Content-Type": "application/json"}
    if token is not None:
        headers["x-write-token"] = token
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(base + path, data, headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            return r.status, json.loads(r.read())
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def histories(csv: Path, max_vehicles: int):
    seen = 0
    pending = None
    for chunk in pd.read_csv(csv, chunksize=50000):
        if pending is not None:
            chunk = pd.concat([pending, chunk])
        last = chunk.vehicle_id.iloc[-1]
        pending = chunk[chunk.vehicle_id == last]
        for vid, h in chunk[chunk.vehicle_id != last].groupby("vehicle_id", sort=False):
            if len(h) > 500:
                continue
            sensors = [c for c in h.columns if c not in ("vehicle_id", "time_step")]
            yield {
                "vehicle_id": int(vid),
                "observations": [
                    {
                        "time_step": float(r.time_step),
                        "values": {c: None if pd.isna(r[c]) else float(r[c]) for c in sensors},
                    }
                    for _, r in h.sort_values("time_step").iterrows()
                ],
            }
            seen += 1
            if seen >= max_vehicles:
                return


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base", default="http://127.0.0.1:8023")
    p.add_argument("--container", default="scania-gmao-roles")
    p.add_argument("--db", default="/state/orders-test.db")
    p.add_argument("--token-file", type=Path, required=True)
    p.add_argument(
        "--csv", type=Path, default=Path("data/raw/scania/validation_operational_readouts.csv")
    )
    p.add_argument("--max-vehicles", type=int, default=2000)
    p.add_argument(
        "--out", type=Path, default=Path("reports/scania-docker/gmao/11-workflow-roles.json")
    )
    a = p.parse_args()
    env = dict(line.split("=", 1) for line in a.token_file.read_text().splitlines() if "=" in line)
    token = env["SCANIA_WRITE_TOKEN"].strip()  # agent: proposals only
    human = env["SCANIA_APPROVER_TOKEN"].strip()  # DEMO_APPROVER: approvals only
    checks, ok = [], True

    def counts():
        out = subprocess.run(
            ["docker", "exec", a.container, "python", "-c", COUNT_SQL, a.db],
            capture_output=True,
            text=True,
            check=True,
        )
        return json.loads(out.stdout)

    def check(name, cond, **evidence):
        nonlocal ok
        ok &= bool(cond)
        checks.append({"check": name, "passed": bool(cond), **evidence, "db": counts()})
        print("OK " if cond else "KO ", name, json.dumps(evidence, default=str)[:160])

    now = datetime.now(UTC).replace(microsecond=0)
    future = {
        "start": (now + timedelta(days=2)).isoformat(),
        "end": (now + timedelta(days=2, hours=2)).isoformat(),
    }
    future2 = {
        "start": (now + timedelta(days=3)).isoformat(),
        "end": (now + timedelta(days=3, hours=2)).isoformat(),
    }
    past = {
        "start": (now - timedelta(days=1)).isoformat(),
        "end": (now - timedelta(days=1) + timedelta(hours=2)).isoformat(),
    }
    deadline = (now + timedelta(days=7)).isoformat()

    def constraints(*slots):
        return {
            "slots": list(slots),
            "inspection_minutes": 60,
            "deadline": deadline,
            "planning_source": "DEMONSTRATION_MANUAL",
        }

    start = counts()
    check("base de test vide au départ", start == {"drafts": 0, "orders": 0}, start=start)

    # 1. Demonstration histories: predictions are read-only.
    inspect, monitor, scanned = None, None, 0
    for body in histories(a.csv, a.max_vehicles):
        scanned += 1
        s, r = call(a.base, "POST", "/predict", body)
        if s != 200 or r["data_incomplete"]:
            continue
        if r["risk_within_48_steps"] >= r["threshold"] and inspect is None:
            inspect = (body, r)
        elif r["risk_within_48_steps"] < r["threshold"] and monitor is None:
            monitor = (body, r)
        if inspect and monitor:
            break
    check(
        "historiques de démonstration trouvés, /predict sans écriture",
        inspect is not None and monitor is not None and counts() == start,
        scanned=scanned,
        inspection_vehicle=inspect and inspect[0]["vehicle_id"],
        inspection_risk=inspect and inspect[1]["risk_within_48_steps"],
        monitor_vehicle=monitor and monitor[0]["vehicle_id"],
        monitor_risk=monitor and monitor[1]["risk_within_48_steps"],
        threshold=(inspect or monitor)[1]["threshold"],
    )
    if inspect is None:
        raise SystemExit("Aucun historique au-dessus du seuil : approbation non testable.")
    req = {**inspect[0], "constraints": constraints(past, future)}

    # 2. Authentication: nothing written without a valid token.
    s1, _ = call(a.base, "POST", "/agent/proposals", req)
    s2, _ = call(a.base, "POST", "/agent/proposals", req, token="wrong-token")
    s3, _ = call(a.base, "POST", "/gmao-mock/drafts/x/approve", {})
    s4, _ = call(a.base, "POST", "/agent/proposals", req, token=human)
    check(
        "sans jeton, jeton faux ou jeton d'approbateur : proposition refusée, rien écrit",
        (s1, s2, s3, s4) == (403, 403, 403, 403) and counts() == start,
        no_token=s1,
        wrong_token=s2,
        approve_no_token=s3,
        approver_token_proposes=s4,
    )

    # 3. Proposal: a draft only, pending human approval; no work order.
    s, prop = call(a.base, "POST", "/agent/proposals", req, token=token)
    d = prop["proposal"]
    check(
        "proposition = brouillon en attente, aucun ordre de travail",
        s == 200
        and d["status"] == "PENDING_HUMAN_APPROVAL"
        and d["action"] == "INSPECTION_REVIEW"
        and d["plan"]["slot"] == future
        and counts() == {"drafts": 1, "orders": 0},
        status=s,
        draft_id=d["draft_id"],
        action=d["action"],
        plan=d["plan"],
        trace=prop["trace"],
        agent_type=prop["agent_type"],
        automatic_maintenance_authorized=False,
    )

    s, again = call(a.base, "POST", "/agent/proposals", req, token=token)
    check(
        "proposition rejouée : même brouillon, pas de doublon",
        s == 200
        and again["proposal"]["draft_id"] == d["draft_id"]
        and counts() == {"drafts": 1, "orders": 0},
        draft_id=again["proposal"]["draft_id"],
    )

    # 4. Refusals: nothing becomes a work order without a valid human approval.
    s_m, pm = call(
        a.base,
        "POST",
        "/agent/proposals",
        {**monitor[0], "constraints": constraints(future)},
        token=token,
    )
    s_ma, _ = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{pm['proposal']['draft_id']}/approve",
        {},
        token=human,
    )
    s_p, pp = call(
        a.base,
        "POST",
        "/agent/proposals",
        {**inspect[0], "constraints": constraints(past)},
        token=token,
    )
    s_pa, _ = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{pp['proposal']['draft_id']}/approve",
        {},
        token=human,
    )
    s_u, _ = call(a.base, "POST", "/gmao-mock/drafts/unknown/approve", {}, token=human)
    s_e, _ = call(
        a.base, "POST", f"/gmao-mock/drafts/{d['draft_id']}/approve", {"approver": ""}, token=human
    )
    s_b, _ = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{d['draft_id']}/approve",
        {"approver": "   "},
        token=human,
    )
    s_s, _ = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{d['draft_id']}/approve",
        {"approver": "SOMEONE_ELSE"},
        token=human,
    )
    s_a, _ = call(a.base, "POST", f"/gmao-mock/drafts/{d['draft_id']}/approve", {}, token=token)
    s_w, _ = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{d['draft_id']}/approve",
        {},
        token="wrong-token",
    )
    check(
        "approbations invalides refusées, toujours aucun ordre",
        (s_ma, s_pa, s_u, s_e, s_b, s_s, s_a, s_w) == (409, 409, 404, 422, 403, 403, 403, 403)
        and pm["proposal"]["action"] == "MONITOR"
        and pp["proposal"]["plan"]["status"] == "HUMAN_SCHEDULING_REQUIRED"
        and counts()["orders"] == 0,
        monitor_draft=s_ma,
        past_slot_only=s_pa,
        unknown=s_u,
        empty_approver=s_e,
        blank_approver=s_b,
        declared_other_name=s_s,
        agent_token_approves=s_a,
        wrong_token=s_w,
        monitor_action=pm["proposal"]["action"],
        past_slot_plan=pp["proposal"]["plan"]["status"],
    )

    # 5. Human approval creates exactly one work order; replays are idempotent.
    s, order = call(a.base, "POST", f"/gmao-mock/drafts/{d['draft_id']}/approve", {}, token=human)
    check(
        "validation humaine -> un ordre OPEN, approbateur identifié par le serveur",
        s == 200
        and order["status"] == "OPEN"
        and order["approver"] == APPROVER
        and order["draft_id"] == d["draft_id"]
        and counts()["orders"] == 1,
        status=s,
        order_id=order["id"],
        approver=order["approver"],
        approved_at=order["approved_at"],
        slot=order["plan"]["slot"],
    )
    s2, o2 = call(a.base, "POST", f"/gmao-mock/drafts/{d['draft_id']}/approve", {}, token=human)
    s3, o3 = call(
        a.base,
        "POST",
        f"/gmao-mock/drafts/{d['draft_id']}/approve",
        {"approver": APPROVER},
        token=human,
    )
    check(
        "approbation rejouée (sans nom ou nom correct) : même ordre, pas de doublon",
        (s2, s3) == (200, 200) and o2 == order and o3 == order and counts()["orders"] == 1,
        order_id=o3["id"],
        approver_kept=o3["approver"],
    )
    s, replay = call(a.base, "POST", "/agent/proposals", req, token=token)
    r = replay["proposal"]
    check(
        "brouillon marqué APPROVED après validation, même identifiant",
        s == 200
        and r["draft_id"] == d["draft_id"]
        and r["status"] == "APPROVED"
        and r["order_id"] == order["id"]
        and r["approver"] == APPROVER
        and counts() == {"drafts": 3, "orders": 1},
        draft_status=r["status"],
        order_id=r.get("order_id"),
        approver=r.get("approver"),
    )

    s, p2 = call(
        a.base,
        "POST",
        "/agent/proposals",
        {**inspect[0], "constraints": constraints(future2)},
        token=token,
    )
    k2 = p2["proposal"]["draft_id"]
    with ThreadPoolExecutor(8) as pool:
        res = list(
            pool.map(
                lambda i: call(
                    a.base,
                    "POST",
                    f"/gmao-mock/drafts/{k2}/approve",
                    {},
                    token=human,
                ),
                range(8),
            )
        )
    ids = {r[1]["id"] for r in res if r[0] == 200}
    check(
        "8 approbations concurrentes d'un nouveau brouillon : un seul ordre",
        all(r[0] == 200 for r in res) and len(ids) == 1 and counts()["orders"] == 2,
        statuses=[r[0] for r in res],
        order_ids=sorted(ids),
    )

    report = {
        "checked_at": datetime.now(UTC).isoformat(),
        "api": a.base,
        "isolated_db": f"{a.container}:{a.db}",
        "data": "validation_operational_readouts.csv (no labels, test or holdout)",
        "token": "throw-away, read from a file outside the repository, never logged",
        "checks": checks,
        "all_passed": bool(ok),
        "note": "Workflow and safeguard check only; not a model-quality validation. "
        "The model remains RESEARCH_ONLY.",
    }
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        newline="\n",
        encoding="utf-8",
    )
    print("all_passed:", report["all_passed"])
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
