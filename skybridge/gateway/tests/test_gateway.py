import pytest

from app.config import parse_api_keys
from app.ratelimit import TokenBucketLimiter
from tests.conftest import HEADERS


def test_probes_need_no_key(client):
    assert client.get("/health").json() == {"status": "ok", "service": "gateway"}
    assert client.get("/ready").json() == {"status": "ok"}
    assert "gateway_requests_total" in client.get("/metrics").text


def test_ready_reports_down_upstream(client, upstreams):
    upstreams.telemetry_down = True
    response = client.get("/ready")
    assert response.status_code == 503 and response.json()["down"] == ["telemetry"]


@pytest.mark.parametrize("headers", [{}, {"X-API-Key": "wrong"}])
def test_requests_without_valid_key_are_rejected(client, headers):
    assert client.get("/v1/airports", headers=headers).status_code == 401


def test_list_airports_and_status(client):
    airports = client.get("/v1/airports", headers=HEADERS).json()["airports"]
    assert [a["icao"] for a in airports] == ["VOBL", "KJFK"]
    assert client.get("/v1/status", headers=HEADERS).json()["active_provider"] == "adsb.lol"


def test_aircraft_normalises_icao_and_forwards_limit(client, upstreams):
    body = client.get("/v1/airports/vobl/aircraft?limit=5", headers=HEADERS).json()
    assert body["airport"] == "VOBL"
    params = upstreams.calls[-1].url.params
    assert params["airport"] == "VOBL" and params["limit"] == "5"


def test_events_forwards_since(client, upstreams):
    client.get("/v1/airports/KJFK/events?since=123.5", headers=HEADERS)
    assert upstreams.calls[-1].url.params["since"] == "123.5"


@pytest.mark.parametrize(
    "path",
    [
        "/v1/airports/VO/aircraft",
        "/v1/airports/V0BL/summary",
        "/v1/airports/KJFK/aircraft?limit=0",
        "/v1/airports/KJFK/events?limit=9999",
    ],
)
def test_input_validation(client, path):
    assert client.get(path, headers=HEADERS).status_code == 422


def test_summary_combines_both_upstreams(client):
    body = client.get("/v1/airports/VOBL/summary", headers=HEADERS).json()
    assert body["degraded"] is False and body["missing"] == []
    assert body["traffic"]["tracked"] == 10
    assert body["weather"]["source"] == "metar"
    assert body["airport"]["iata"] == "BLR"


def test_summary_degrades_when_telemetry_is_down(client, upstreams):
    upstreams.telemetry_down = True
    body = client.get("/v1/airports/VOBL/summary", headers=HEADERS).json()
    assert body["degraded"] is True and body["missing"] == ["telemetry"]
    assert body["traffic"] is None and body["weather"]["source"] == "metar"


def test_summary_degrades_when_collector_is_down(client, upstreams):
    upstreams.collector_down = True
    body = client.get("/v1/airports/KJFK/summary", headers=HEADERS).json()
    assert body["missing"] == ["collector"] and body["traffic"]["tracked"] == 131


def test_summary_fails_when_everything_is_down(client, upstreams):
    upstreams.collector_down = upstreams.telemetry_down = True
    assert client.get("/v1/airports/KJFK/summary", headers=HEADERS).status_code == 502


def test_summary_unknown_airport_is_404(client):
    assert client.get("/v1/airports/ZZZZ/summary", headers=HEADERS).status_code == 404


def test_upstream_timeout_maps_to_504_and_errors_to_502(client, upstreams):
    upstreams.telemetry_down = True
    assert client.get("/v1/airports/VOBL/aircraft", headers=HEADERS).status_code == 504
    upstreams.telemetry_down = False
    upstreams.telemetry_status = 500
    assert client.get("/v1/airports/VOBL/aircraft", headers=HEADERS).status_code == 502


def test_rate_limit_is_per_client_with_retry_after(make_client):
    client = make_client(rps=0.1, burst=2)
    assert client.get("/v1/airports", headers=HEADERS).status_code == 200
    assert client.get("/v1/airports", headers=HEADERS).status_code == 200
    limited = client.get("/v1/airports", headers=HEADERS)
    assert limited.status_code == 429 and int(limited.headers["Retry-After"]) >= 1
    assert client.get("/v1/airports", headers={"X-API-Key": "other-key"}).status_code == 200


def test_metrics_label_routes_by_template_and_count_failures(client):
    client.get("/v1/airports/VOBL/aircraft", headers=HEADERS)
    client.get("/v1/airports")
    text = client.get("/metrics").text
    assert 'route="/v1/airports/{icao}/aircraft"' in text
    assert 'gateway_auth_failures_total{reason="missing"}' in text
    assert 'gateway_upstream_requests_total{outcome="ok",upstream="telemetry"}' in text


def test_token_bucket_refills_over_time():
    now = [0.0]
    limiter = TokenBucketLimiter(rate=1.0, burst=2, clock=lambda: now[0])
    assert limiter.allow("a")[0] and limiter.allow("a")[0]
    allowed, wait = limiter.allow("a")
    assert not allowed and wait == pytest.approx(1.0)
    now[0] += 1.0
    assert limiter.allow("a")[0]


def test_parse_api_keys():
    assert parse_api_keys("a:k1, b:k2") == {"k1": "a", "k2": "b"}
    with pytest.raises(ValueError):
        parse_api_keys("broken")
