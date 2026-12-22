"""Demonstration UI and frozen demonstration set (no model, no holdout)."""

import json
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

from scania.api import create_app
from scania.demo import PER_CATEGORY, choose
from tests.test_scania_api_c1 import REQ, bundle

STATIC = Path(__file__).resolve().parents[1] / "scania" / "static"


def client(tmp_path, demo=None):
    return TestClient(create_app(bundle(0.5), "1", tmp_path / "o.db", demo or tmp_path / "none"))


def test_ui_served_with_audit_notice_and_strict_headers(tmp_path):
    with client(tmp_path) as c:
        r = c.get("/ui")
        assert r.status_code == 200 and "default-src 'self'" in r.headers["content-security-policy"]
        assert "Score non calibré, ce n'est pas une probabilité" in r.text
        assert "Véhicules de démonstration ayant servi à l'entraînement" not in r.text
        assert 'id="tech"' in r.text and 'id="t-status"' in r.text
        assert c.get("/ui/app.js").status_code == 200 and c.get("/ui/style.css").status_code == 200


def test_ui_never_stores_or_embeds_tokens():
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    for bad in ("localStorage", "sessionStorage", "document.cookie", "console.", "?token"):
        assert bad not in js
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    assert 'type="password"' in html and "value=" not in html.split("agent-token")[1][:80]


def test_demo_endpoints_check_manifest_hash(tmp_path):
    demo = tmp_path / "demo"
    (demo / "vehicles").mkdir(parents=True)
    path = demo / "vehicles" / "1.json"
    path.write_text(json.dumps(REQ))
    import hashlib

    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    (demo / "manifest.json").write_text(
        json.dumps({"notice": "n", "vehicles": [{"vehicle_id": 1, "payload_sha256": sha}]})
    )
    with client(tmp_path, demo) as c:
        assert c.get("/demo/vehicles").json()["vehicles"][0]["vehicle_id"] == 1
        assert c.get("/demo/vehicles/1").json() == REQ
        assert c.get("/demo/vehicles/2").status_code == 404
        path.write_text(json.dumps({**REQ, "vehicle_id": 9}))
        assert c.get("/demo/vehicles/1").status_code == 500


def test_status_endpoint_is_read_only(tmp_path, monkeypatch):
    monkeypatch.setenv("SCANIA_WRITE_TOKEN", "agent-test-token")
    with client(tmp_path) as c:
        headers = {"x-write-token": "agent-test-token"}
        assert c.get("/gmao-mock/drafts/" + "0" * 64, headers=headers).status_code == 404
        assert c.get("/gmao-mock/drafts/bad", headers=headers).status_code == 404
        d = c.post(
            "/agent/proposals",
            json={**REQ, "constraints": {}},
            headers={"x-write-token": "agent-test-token"},
        ).json()["proposal"]
        assert c.get(f"/gmao-mock/drafts/{d['draft_id']}").status_code == 503
        assert (
            c.get(
                f"/gmao-mock/drafts/{d['draft_id']}", headers={"x-write-token": "bad"}
            ).status_code
            == 503
        )
        s = c.get(f"/gmao-mock/drafts/{d['draft_id']}", headers=headers).json()
        assert s["work_order"] is None and s["draft"]["status"] == "PENDING_HUMAN_APPROVAL"
        assert (
            c.get(f"/gmao-mock/drafts/{d['draft_id']}", headers=headers).json()["work_order"]
            is None
        )


def test_choose_is_fixed_and_refuses_reserved():
    ev = pd.DataFrame(
        {
            "vehicle_id": range(60),
            "pos": [3] * 60,
            "repaired": [1] * 40 + [0] * 20,
            "target": [1] * 20 + [0] * 40,
        }
    )
    a, b = choose(ev, set()), choose(ev, set())
    assert a.vehicle_id.tolist() == b.vehicle_id.tolist()
    assert (a.category.value_counts() == PER_CATEGORY).all() and len(a) == 3 * PER_CATEGORY
    with pytest.raises(ValueError):
        choose(ev, {0})


MANIFEST = Path(__file__).resolve().parents[1] / "data/processed/scania-demo/manifest.json"


@pytest.mark.skipif(not MANIFEST.exists(), reason="demonstration set not built")
def test_real_demo_set_has_no_reserved_vehicle():
    from scania.holdout_v1 import reserved_ids

    m = json.loads(MANIFEST.read_text())
    ids = {v["vehicle_id"] for v in m["vehicles"]}
    assert len(ids) == 6 and not ids & set(reserved_ids())
    assert all(v["training_vehicle"] for v in m["vehicles"]) and m["sources_unchanged_after"]


def test_ui_hides_empty_panels_and_keeps_context_apart():
    css = (STATIC / "style.css").read_text(encoding="utf-8")
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "[hidden] { display: none !important; }" in css
    for panel in (
        'id="history" hidden',
        'id="score-box" hidden',
        'id="context-card" data-empty="true" hidden',
    ):
        assert panel in html
    # The known outcome of a demo vehicle is shown only after the analysis.
    assert js.index('$("c-label").textContent') > js.index("async function score()")
    assert "category_label" not in js.split("async function score()")[0]
    assert "Seuil d'alerte non dépassé — aucun risque exclu" in js
    # Changing step must not bring back a panel that has nothing to show.
    assert 'id="context-card" data-empty="true" hidden' in html
    assert '|| panel.dataset.empty === "true"' in js
    assert "Causes potentielles" not in html  # SHAP factors are not mechanical causes


def test_ui_has_no_remote_resource():
    for name in ("ui.html", "style.css", "app.js"):
        text = (STATIC / name).read_text(encoding="utf-8")
        assert "http://" not in text and "https://" not in text and "@import" not in text


def test_ui_ignores_responses_for_a_previous_vehicle():
    """Each vehicle selection starts a new generation; late responses are dropped."""
    js = (STATIC / "app.js").read_text(encoding="utf-8")
    assert "const gen = ++state.gen;" in js.split("async function chooseVehicle()")[1][:120]
    for handler in (
        "async function score()",
        "async function propose()",
        "async function approve()",
        "async function reject()",
        "async function status()",
    ):
        body = js.split(handler)[1].split("\nasync function")[0].split("\nfunction")[0]
        assert "const gen = state.gen;" in body and "stale(gen)" in body, handler
