"""Recette isolée, uniquement sur le projet Compose de démonstration Windows."""

import hashlib
import json
import math
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path

import httpx
import numpy as np
import paho.mqtt.client as mqtt
import psutil
import psycopg
from dotenv import dotenv_values

from ingestion.scania_validate import readout_payload, sensor_names, topic_for
from scania.agent_service import Workshop, constraints
from scania.replay import demo_fleet

HOME = Path("artifacts/asmaa-win")
OUT = HOME / "validation.json"
CLOCK = time.perf_counter_ns


def require(ok: bool, message: str) -> None:
    if not ok:
        raise RuntimeError(message)


def summarize(values: list) -> dict:
    if not values:
        return {"n": 0}
    return {
        "n": len(values),
        "median_ms": round(float(np.median(values)), 3),
        "p95_ms": round(float(np.percentile(values, 95)), 3),
        "max_ms": round(max(values), 3),
    }


def run() -> None:
    env = dotenv_values(HOME / ".env")
    require(
        env["POSTGRES_DB"] == "asmaa_validation" and not OUT.exists(), "Base ou sortie inattendue"
    )
    params = dict(
        host="127.0.0.1",
        port=5433,
        dbname="asmaa_validation",
        user=env["POSTGRES_USER"],
        password=env["POSTGRES_PASSWORD"],
        autocommit=True,
    )
    api = httpx.Client(base_url="http://127.0.0.1:8002", timeout=45, trust_env=False)
    h = api.get("/health").raise_for_status().json()
    selection = json.loads(Path("config/scania/selection-c1-final.json").read_bytes())
    require(
        h["model_sha256"] == selection["model_sha256"]
        and h["sha256_verified"]
        and h["threshold"] == selection["threshold"]
        and h["model_name"] == selection["name"],
        "C1",
    )
    folds = Path("data/processed/scania-dev-consolidated/folds.csv").read_bytes()
    require(
        hashlib.sha256(folds).hexdigest()
        == "3f4f37beef6a8342ca8c27c7c4b885167abf3ca6d20f24ba3e5f1ce00a24f9d4",
        "Plis",
    )
    allowed = {int(r.split(b",")[0]) for r in folds.splitlines()[1:]}
    manifest = Path("data/processed/scania-demo/manifest.json").read_bytes()
    require(
        hashlib.sha256(manifest).hexdigest()
        == "1fe65cd4f48640bb71d964415ff1db0da8c13af7b51b060c0fb3eb2665d74173",
        "Manifeste de démonstration",
    )
    data, vehicles = demo_fleet()
    require(len(vehicles) == 6 and all(v["vehicle_id"] in allowed for v in vehicles), "Population")
    memory = []

    def reserve():
        memory.append(psutil.virtual_memory().available // 2**20)
        require(memory[-1] > 1536, "Réserve mémoire")

    reserve()
    events = {}
    for r in data.sort_values(["time_step", "vehicle_id"]).to_dict("records"):
        key = (int(r["vehicle_id"]), float(r["time_step"]))
        values = {s: None if r[s] is None or math.isnan(r[s]) else r[s] for s in sensor_names()}
        events[key] = readout_payload(*key, values)
    require(len(events) == len(data), "Clés ambiguës")
    with psycopg.connect(**params) as db:
        require(
            db.execute(
                "SELECT (SELECT count(*) FROM scania_vehicles)"
                "+(SELECT count(*) FROM scania_risk)+(SELECT count(*) FROM scania_readouts)"
                "+(SELECT count(*) FROM scania_proposals)"
            ).fetchone()[0]
            == 0,
            "Projet déjà utilisé",
        )
        for v in vehicles:
            db.execute(
                "INSERT INTO scania_vehicles(vehicle_id,source,category) VALUES(%s,%s,%s)",
                (v["vehicle_id"], "demo", v["category"]),
            )
        sent = {}

        def observe():
            seen = {}
            until = time.monotonic() + 180
            progress = 0
            with psycopg.connect(**params) as reader:
                while len(seen) < len(events) and time.monotonic() < until:
                    rows = reader.execute(
                        "SELECT vehicle_id,time_step,alert FROM scania_risk"
                    ).fetchall()
                    now = CLOCK()
                    for vid, t, alert in rows:
                        seen.setdefault((vid, t), (now, alert))
                    if len(sent) > progress:
                        progress = len(sent)
                        until = time.monotonic() + 180
                    time.sleep(0.05)
            return seen

        client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
        client.connect("127.0.0.1", 1883)
        client.loop_start()
        with ThreadPoolExecutor(max_workers=1) as pool:
            future = pool.submit(observe)
            try:
                last = CLOCK()
                for key, payload in events.items():
                    reserve()
                    topic = topic_for(key[0])
                    if sent:
                        time.sleep(max(0, 0.2 - (CLOCK() - last) / 1e9))
                    last = CLOCK()
                    sent[key] = last
                    receipt = client.publish(topic, payload, qos=1)
                    receipt.wait_for_publish(timeout=10)
                    require(receipt.is_published(), "Acquittement")
                seen = future.result()
            finally:
                client.disconnect()
                client.loop_stop()
        reserve()
        elapsed = {k: (ts - sent[k]) / 1e6 for k, (ts, _) in seen.items()}
        risk = db.execute(
            "SELECT vehicle_id,time_step,risk_score,alert,data_incomplete,model_name,"
            "model_version,model_sha256,threshold,jsonb_array_length(factors) FROM scania_risk"
        ).fetchall()
        for row in risk:
            require(
                row[5:9] == (h["model_name"], h["model_version"], h["model_sha256"], h["threshold"])
                and row[3] == (row[2] >= row[8]),
                "Identité du score",
            )
        report = {
            "health": h,
            "logical_cpu": psutil.cpu_count(),
            "ram_mib": psutil.virtual_memory().total // 2**20,
            "published": len(sent),
            "hz": round((len(sent) - 1) * 1e9 / (max(sent.values()) - min(sent.values())), 4),
            "readouts": db.execute("SELECT count(*) FROM scania_readouts").fetchone()[0],
            "all": summarize(list(elapsed.values())),
            "alert": summarize([v for k, v in elapsed.items() if seen[k][1]]),
            "unobserved": len(sent) - len(seen),
            "shap_nonempty": sum(r[9] > 0 for r in risk),
            "observations_ms": [
                [i, round(elapsed[k], 3), seen[k][1]] for i, k in enumerate(sent) if k in seen
            ],
        }
        (HOME / "latency.json").write_text(json.dumps(report, indent=2), encoding="utf8")
        print(report["all"], report["alert"], flush=True)
        require(sent.keys() == seen.keys(), "Couverture incomplète")
        time.sleep(22)
        drafts = db.execute(
            "SELECT draft_id,vehicle_id,time_step,created_at FROM scania_proposals "
            "ORDER BY created_at"
        ).fetchall()
        require(drafts, "Aucune proposition")
        agent = env["SCANIA_WRITE_TOKEN"]
        approver = (HOME / ".scania-approver-token").read_text().strip()

        def post(path, body, token, code):
            res = api.post(path, json=body, headers={"x-write-token": token} if token else {})
            require(res.status_code == code, f"{path}: HTTP {res.status_code}")
            return res.json()

        w = Workshop.load()
        body = api.get("/demo/vehicles/29151").raise_for_status().json()
        body["constraints"] = constraints(w, datetime.now(UTC), [])
        for token in (None, "invalid", approver):
            post("/agent/proposals", body, token, 403)
        examined = []
        slots = []
        for key, v, t, created in drafts:
            url = "/gmao-mock/drafts/" + key

            def status(path=url):
                return api.get(path).raise_for_status().json()

            before = status()
            if (
                before["draft"]["action"] != "INSPECTION_REVIEW"
                or not before["draft"]["plan"]["slot"]
            ):
                continue
            require(
                before["work_order"] is None
                and before["draft"]["status"] == "PENDING_HUMAN_APPROVAL",
                "Ordre prématuré",
            )
            for token in (None, "invalid", agent):
                post(url + "/approve", {}, token, 403)
            post(url + "/approve", {"approver": "OTHER"}, approver, 403)
            require(status()["work_order"] is None, "Contrôle des rôles")
            order = post(url + "/approve", {}, approver, 200)
            again = post(url + "/approve", {}, approver, 200)
            slot = order["plan"]["slot"]
            a, b = [datetime.fromisoformat(slot[k]) for k in ("start", "end")]
            signed = datetime.fromisoformat(order["approved_at"])
            score = next(r for r in risk if r[:2] == (v, t))
            checks = {
                "identity": (
                    order["vehicle_id"],
                    order["observation_step"],
                    order["model_name"],
                    order["model_version"],
                )
                == (v, t, score[5], score[6])
                and abs(order["risk_score"] - score[2]) <= 1e-12,
                "action": order["action"] == "INSPECTION_REVIEW" and score[3] and not score[4],
                "slot": order["plan"]["source"] == "WORKSHOP_CALENDAR"
                and signed < a < b <= created + timedelta(days=7)
                and b - a == timedelta(minutes=60)
                and any(
                    s["start"] == slot["start"] and s["end"] == slot["end"]
                    for s in constraints(w, created, [])["slots"]
                )
                and all(not (a < y and b > x) for x, y in slots),
                "approval": order["status"] == "OPEN"
                and order["approver"] == "REVUE_DEMO"
                and signed >= created,
                "repeat": order == again == status()["work_order"] and order["draft_id"] == key,
            }
            slots.append((a, b))
            for _ in range(60):
                result = db.execute(
                    "SELECT status,order_id,approver FROM scania_proposals WHERE draft_id=%s",
                    (key,),
                ).fetchone()
                if result[0] == "APPROVED":
                    break
                time.sleep(1)
            checks["tracking"] = result == ("APPROVED", order["id"], order["approver"])
            examined.append(checks)
        reserve()
        report.update(
            drafts=len(drafts),
            orders=len(examined),
            checks=examined,
            conforming=sum(all(x.values()) for x in examined),
            denials=3 + 4 * len(examined),
            notifications=db.execute("SELECT count(*) FROM notifications").fetchone()[0],
            min_sampled_mib=min(memory),
        )
        OUT.write_text(json.dumps(report, indent=2) + "\n", encoding="utf8")
        print({k: v for k, v in report.items() if k != "observations_ms"})


if __name__ == "__main__":
    run()
