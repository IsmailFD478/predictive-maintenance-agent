"""Unified SCANIA single-entry page, isolation and compatibility checks."""

from pathlib import Path

from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import bundle

STATIC = Path(__file__).resolve().parents[1] / "scania" / "static"


def test_single_page_contains_both_workflows(tmp_path):
    with TestClient(create_app(bundle(0.5), "unit-test", tmp_path / "orders.db")) as c:
        page = c.get("/ui")
        assert page.status_code == 200
        assert 'id="suite-tabs"' in page.text
        assert 'id="suite-analysis"' in page.text
        assert 'id="suite-decisions"' in page.text
        assert 'id="vehicle"' in page.text
        assert 'id="access-form"' in page.text
        assert 'id="decision-rows"' in page.text
        assert 'id="btn-approve"' in page.text
        assert 'id="csv"' in page.text
        assert "<iframe" not in page.text.lower()
        assert 'type="password"' in page.text
        assert 'src="/decision-center/app.js"' in page.text
        assert 'src="/decision-center/unified.js"' in page.text
        assert 'href="/decision-center/unified.css"' in page.text
        assert page.headers["cache-control"] == "no-store"


def test_unified_files_serve_strict_headers_and_legacy_page(tmp_path):
    with TestClient(create_app(bundle(0.5), "unit-test", tmp_path / "orders.db")) as c:
        for path in ("/decision-center/unified.js", "/decision-center/unified.css"):
            response = c.get(path)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert "default-src 'self'" in response.headers["content-security-policy"]
        assert c.get("/decision-center").status_code == 200


def test_unified_navigation_preserves_roles_and_scopes_styles():
    js = (STATIC / "decision_center_unified.js").read_text(encoding="utf-8")
    css = (STATIC / "decision_center_unified.css").read_text(encoding="utf-8")
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    for forbidden in ("localStorage", "sessionStorage", "document.cookie", "innerHTML"):
        assert forbidden not in js
    assert 'document.getElementById("disconnect")' in js
    assert '"agent-token", "approver-token"' in js
    assert "#suite-decisions .metrics" in css
    assert "#suite-decisions .card" in css
    assert "#suite-decisions table" in css
    assert "#suite-decisions" in css
    assert 'data-suite-target="analysis"' in html
    assert 'data-suite-target="decisions"' in html
    assert "http://" not in css and "https://" not in css
    assert "http://" not in js and "https://" not in js


def test_removed_reference_copy_is_absent_but_audit_and_workflow_remain():
    html = (STATIC / "ui.html").read_text(encoding="utf-8")
    for removed in (
        "Parcours d’analyse prédictive",
        "Véhicules de démonstration ayant servi à l'entraînement",
        "badge-research",
        "badge-ghost",
        "badge-model",
        "Limites scientifiques à connaître",
        "Prototype de recherche. Score C1 non calibré",
    ):
        assert removed not in html
    assert 'id="tech"' in html
    assert 'id="t-status"' in html
    assert "GMAO simulée" in html
