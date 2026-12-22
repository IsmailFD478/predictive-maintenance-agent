"""Operational fleet endpoints use ingested data and the stored C1 score."""

from types import SimpleNamespace

from fastapi.testclient import TestClient

from scania.api import create_app
from tests.test_scania_api_c1 import bundle


class Database:
    def __enter__(self):
        return self

    def __exit__(self, *_args):
        return None

    def execute(self, query, params):
        if "GROUP BY" in query:
            self.rows = [(7, 2, 1.0, 2.0, 0.7, 0.5, True, False)]
        elif "DISTINCT ON" in query:
            self.rows = [(1.0, 0.2, 0.5, False), (2.0, 0.7, 0.5, True)]
        elif "FROM scania_readouts" in query:
            self.rows = [(2.0, {"anon": 2.0}), (1.0, {"anon": 1.0})]
        else:
            self.rows = [(2.0, 0.7, 0.5, True, [], "C1", "v1", None, False)]
        return self

    def fetchall(self):
        return self.rows

    def fetchone(self):
        return self.rows[0]


def test_operational_vehicle_is_available_without_demo_json(tmp_path, monkeypatch):
    monkeypatch.setattr("scania.api.get_settings", lambda: SimpleNamespace(postgres_dsn="test"))
    monkeypatch.setattr("scania.api.psycopg.connect", lambda _dsn: Database())
    with TestClient(create_app(bundle(0.5), "test", tmp_path / "orders.db", tmp_path)) as client:
        listing = client.get("/fleet/vehicles", params={"search": "7", "limit": 5})
        assert listing.status_code == 200
        assert listing.json()["vehicles"][0]["vehicle_id"] == 7
        assert listing.json()["vehicles"][0]["risk_score"] == 0.7
        assert listing.json()["vehicles"][0]["alert"] is True
        vehicle = client.get("/fleet/vehicles/7")
        assert vehicle.status_code == 200
        assert [r["time_step"] for r in vehicle.json()["observations"]] == [1.0, 2.0]
        assert vehicle.json()["latest_score"]["model_name"] == "C1"
        assert [p["risk_score"] for p in vehicle.json()["score_history"]] == [0.2, 0.7]


def test_remaining_time_route_receives_only_the_readouts_of_a_fleet_vehicle(tmp_path, monkeypatch):
    """The page used to send the stored scores too, which /rul rejects (422)."""
    monkeypatch.setattr("scania.api.get_settings", lambda: SimpleNamespace(postgres_dsn="test"))
    monkeypatch.setattr("scania.api.psycopg.connect", lambda _dsn: Database())
    with TestClient(create_app(bundle(0.5), "test", tmp_path / "orders.db", tmp_path)) as client:
        payload = client.get("/fleet/vehicles/7").json()
        assert client.post("/rul", json=payload).status_code == 422
        sent = {k: payload[k] for k in ("vehicle_id", "observations")}
        assert client.post("/rul", json=sent).status_code == 200
        js = client.get("/ui/app.js").text
    call = js.split('api("/rul"')[1].split("});")[0]
    assert "vehicle_id: payload.vehicle_id, observations: payload.observations" in call
