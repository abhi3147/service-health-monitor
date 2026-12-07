import json

import pytest
from fastapi.testclient import TestClient

from app.config import load_airports
from app.main import app


@pytest.fixture()
def client():
    with TestClient(app) as test_client:
        yield test_client


def test_health_is_always_ok(client):
    assert client.get("/health").json() == {"status": "ok", "service": "collector"}


def test_ready_is_503_until_a_poll_succeeds(client):
    response = client.get("/ready")
    assert response.status_code == 503
    body = response.json()
    assert body["status"] == "not_ready"
    assert {p["provider"] for p in body["providers"]} == {"adsb.lol", "adsb.fi"}


def test_status_and_airports_endpoints(client):
    status = client.get("/status").json()
    assert status["active_provider"] is None
    assert len(status["providers"]) == 2

    airports = client.get("/api/airports").json()["airports"]
    assert [a["icao"] for a in airports] == ["VOBL", "KJFK"]
    assert airports[0]["faa"] == {"covered": False}
    assert airports[1]["faa"]["covered"] is True


def test_metrics_expose_the_freshness_and_provider_series(client):
    text = client.get("/metrics").text
    for name in (
        "skybridge_provider_up",
        "skybridge_provider_circuit_open",
        "skybridge_position_age_seconds",
        "skybridge_freshness_cycles_total",
        "skybridge_weather_age_seconds",
    ):
        assert name in text


def test_load_airports_from_file_and_default(tmp_path):
    file = tmp_path / "airports.json"
    file.write_text(json.dumps([{"icao": "EGLL", "iata": "LHR", "name": "Heathrow", "lat": 51.47, "lon": -0.45}]))
    loaded = load_airports(str(file))
    assert loaded[0].icao == "EGLL" and loaded[0].radius_nm == 40
    assert [a.icao for a in load_airports("")] == ["VOBL", "KJFK"]
