import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import httpx  # noqa: E402
import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.config import Settings  # noqa: E402
from app.main import create_app  # noqa: E402

AIRPORTS = {
    "airports": [
        {
            "icao": "VOBL",
            "iata": "BLR",
            "name": "Bengaluru Intl",
            "lat": 13.205,
            "lon": 77.704,
            "radius_nm": 40,
            "last_cycle": {"ok": True, "aircraft": 10},
            "weather": {"source": "metar", "temp_c": 18.0},
            "faa": {"covered": False},
        },
        {
            "icao": "KJFK",
            "iata": "JFK",
            "name": "New York JFK",
            "lat": 40.6,
            "lon": -73.7,
            "radius_nm": 40,
            "last_cycle": None,
            "weather": None,
            "faa": {"covered": True, "delayed": False, "events": [], "age_seconds": 3.0},
        },
    ]
}
SUMMARY = {
    "airports": [
        {"icao": "VOBL", "tracked": 10, "phases": {"ground": 4}, "events": {"arrival": 0, "departure": 1}},
        {"icao": "KJFK", "tracked": 131, "phases": {"ground": 60}, "events": {"arrival": 1, "departure": 0}},
    ]
}


class Upstreams:
    def __init__(self):
        self.collector_down = False
        self.telemetry_down = False
        self.telemetry_status = 200
        self.calls: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        host, path = request.url.host, request.url.path
        if host == "collector":
            if self.collector_down:
                raise httpx.ConnectError("down")
            if path == "/api/airports":
                return httpx.Response(200, json=AIRPORTS)
            if path == "/status":
                return httpx.Response(200, json={"active_provider": "adsb.lol"})
            if path == "/health":
                return httpx.Response(200, json={"status": "ok"})
        if host == "telemetry":
            if self.telemetry_down:
                raise httpx.ConnectTimeout("slow")
            if self.telemetry_status != 200:
                return httpx.Response(self.telemetry_status)
            if path == "/summary":
                return httpx.Response(200, json=SUMMARY)
            if path == "/aircraft":
                return httpx.Response(200, json={"airport": request.url.params["airport"], "aircraft": []})
            if path == "/events":
                return httpx.Response(200, json={"events": [], "query": dict(request.url.params)})
            if path == "/health":
                return httpx.Response(200, json={"status": "ok"})
        return httpx.Response(404)


@pytest.fixture()
def upstreams():
    return Upstreams()


@pytest.fixture()
def make_client(upstreams):
    clients = []

    def build(rps=100.0, burst=100):
        settings = Settings(
            collector_url="http://collector:8100",
            telemetry_url="http://telemetry:8200",
            api_keys={"demo-key": "demo", "other-key": "other"},
            rate_limit_rps=rps,
            rate_limit_burst=burst,
            upstream_timeout=1.0,
        )
        client = TestClient(create_app(settings, transport=httpx.MockTransport(upstreams)))
        client.__enter__()
        clients.append(client)
        return client

    yield build
    for client in clients:
        client.__exit__(None, None, None)


@pytest.fixture()
def client(make_client):
    return make_client()


HEADERS = {"X-API-Key": "demo-key"}
