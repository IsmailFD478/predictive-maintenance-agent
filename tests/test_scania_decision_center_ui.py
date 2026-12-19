"""Security and static-route acceptance for the separate Decision Center UI."""

from pathlib import Path

from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import bundle

STATIC = Path(__file__).resolve().parents[1] / "scania" / "static"


def test_decision_center_static_routes(tmp_path):
    with TestClient(create_app(bundle(0.5), "test", tmp_path / "orders.db")) as client:
        for url in ("/decision-center", "/decision-center/app.js", "/decision-center/style.css"):
            response = client.get(url)
            assert response.status_code == 200
            assert response.headers["cache-control"] == "no-store"
            assert "default-src 'self'" in response.headers["content-security-policy"]
        page = client.get("/decision-center")
        assert "Registre des décisions" in page.text
        assert page.text == client.get("/ui").text


def test_decision_center_no_token_storage_or_remote_resources():
    html = (STATIC / "decision_center.html").read_text(encoding="utf-8")
    js = (STATIC / "decision_center.js").read_text(encoding="utf-8")
    css = (STATIC / "decision_center.css").read_text(encoding="utf-8")
    assert 'type="password"' in html
    assert 'id="access-token"' in html
    assert "X-Write-Token" in js
    assert "textContent" in js
    for source in (html, js, css):
        assert "http://" not in source and "https://" not in source
    for banned in ("localStorage", "sessionStorage", "document.cookie", "innerHTML", "console."):
        assert banned not in js


def test_decision_center_csv_is_only_for_visible_page():
    html = (STATIC / "decision_center.html").read_text(encoding="utf-8")
    js = (STATIC / "decision_center.js").read_text(encoding="utf-8")
    assert "Exporter la page (CSV)" in html
    assert "state.rows" in js
    assert "safeCsv" in js
    assert "[=+\\-@" in js
