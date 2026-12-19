"""Desktop frontend end-to-end integration contracts, without changing model or data."""

from pathlib import Path

from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import bundle

STATIC = Path(__file__).resolve().parents[1] / "scania" / "static"


def test_one_entrypoint_keeps_all_workflow_panels_and_scripts(tmp_path):
    with TestClient(create_app(bundle(0.5), "desktop-test", tmp_path / "orders.db")) as client:
        ui = client.get("/ui")
        assert ui.status_code == 200
        assert ui.headers["cache-control"] == "no-store"
        for marker in (
            'id="suite-analysis"',
            'id="suite-decisions"',
            'id="suite-tabs"',
            'id="btn-score"',
            'id="btn-propose"',
            'id="btn-approve"',
            'id="filter-form"',
            'id="access-form"',
            'id="csv"',
            "/decision-center/unified.css",
            "/decision-center/unified.js",
        ):
            assert marker in ui.text, marker
        assert "<iframe" not in ui.text.lower()
        assert client.get("/decision-center").status_code == 200


def test_desktop_assets_served_with_security_headers(tmp_path):
    with TestClient(create_app(bundle(0.5), "desktop-test", tmp_path / "orders.db")) as client:
        for url in ("/decision-center/unified.js", "/decision-center/unified.css"):
            response = client.get(url)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert "default-src 'self'" in response.headers["content-security-policy"]


def test_workflow_bridge_keeps_separate_auth_and_reuses_existing_api():
    js = (STATIC / "decision_center_unified.js").read_text(encoding="utf-8")
    assert '"agent-token", "approver-token"' in js
    assert 'document.getElementById("disconnect")' in js
    assert "filterHistory(vehicleId)" in js
    assert 'get("filter-form")' in js
    assert 'dispatchEvent(new Event("submit"' in js
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    assert "Retour à l’analyse du véhicule" in html
    assert 'get("suite-from-history")' in js
    assert "Ce véhicule ne figure pas dans le jeu de démonstration" in js
    assert "scania:workflow" not in js  # no invented backend or synthetic workflow
    for forbidden in (
        "localStorage",
        "sessionStorage",
        "document.cookie",
        "innerHTML",
        "console.log(",
    ):
        assert forbidden not in js
    for forbidden in ("http://", "https://", "fetch("):
        assert forbidden not in js


def test_desktop_visual_unification_is_namespaced():
    css = (STATIC / "decision_center_unified.css").read_text(encoding="utf-8")
    for selector in (
        ".suite-workflow",
        ".suite-journey",
        ".suite-primary",
        "#suite-decisions .workspace",
        "#suite-decisions .metrics",
        "#suite-decisions .details",
        "#suite-decisions td.empty",
    ):
        assert selector in css
    assert "@media (prefers-reduced-motion: reduce)" in css
