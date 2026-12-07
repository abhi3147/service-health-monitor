import httpx
from prometheus_client import REGISTRY

from app import metrics
from app.failover import AllProvidersFailed
from app.models import Aircraft, FetchResult
from app.pipeline import Pipeline
from app.telemetry_client import TelemetryClient


class Clock:
    def __init__(self, now=2_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


def make_aircraft(hex_code, observed_at, on_ground=False):
    return Aircraft(
        hex=hex_code,
        callsign="T" + hex_code,
        registration=None,
        type=None,
        lat=13.2,
        lon=77.7,
        alt_baro_ft=None if on_ground else 5000.0,
        on_ground=on_ground,
        gs_kt=100.0,
        track_deg=None,
        baro_rate_fpm=None,
        squawk=None,
        seen_pos_s=0.0,
        observed_at=observed_at,
        source="adsb.lol",
    )


class FakePool:
    def __init__(self):
        self.result = None
        self.error = None

    async def fetch(self, client, airport):
        if self.error:
            raise self.error
        return self.result


class RecordingTelemetry:
    def __init__(self, ok=True):
        self.ok = ok
        self.sent = []

    async def send(self, airport, source, aircraft):
        self.sent.append((airport.icao, source, len(aircraft)))
        return self.ok


def build(settings, clock, pool, telemetry):
    return Pipeline(settings, pool, telemetry, client=None, clock=clock)


def fresh_count(icao, result):
    return metrics.FRESHNESS.labels(icao, result)._value.get()


async def test_fresh_cycle_forwards_and_marks_ready(settings, airports):
    clock = Clock()
    pool, telemetry = FakePool(), RecordingTelemetry()
    pool.result = FetchResult(
        [make_aircraft("a", clock.now - 2), make_aircraft("b", clock.now - 40, True)], 1, 0.2, "adsb.lol"
    )
    pipeline = build(settings, clock, pool, telemetry)
    assert pipeline.ready() is False

    before = fresh_count("VOBL", "fresh")
    summary = await pipeline.poll_airport(airports[0])

    assert summary["ok"] and summary["fresh"] and summary["forwarded"]
    assert summary["aircraft"] == 2 and summary["on_ground"] == 1 and summary["malformed"] == 1
    assert summary["freshest_age_seconds"] == 2.0
    assert telemetry.sent == [("VOBL", "adsb.lol", 2)]
    assert fresh_count("VOBL", "fresh") == before + 1
    assert pipeline.ready() is True
    assert metrics.AIRCRAFT.labels("VOBL")._value.get() == 2


async def test_old_positions_count_as_stale(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.result = FetchResult([make_aircraft("a", clock.now - 90)], 0, 0.2, "adsb.fi")
    pipeline = build(settings, clock, pool, RecordingTelemetry())
    before = fresh_count("VOBL", "stale")
    summary = await pipeline.poll_airport(airports[0])
    assert summary["fresh"] is False
    assert fresh_count("VOBL", "stale") == before + 1


async def test_empty_sky_is_still_fresh(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.result = FetchResult([], 0, 0.1, "adsb.lol")
    summary = await build(settings, clock, pool, RecordingTelemetry()).poll_airport(airports[1])
    assert summary["ok"] and summary["fresh"] and summary["aircraft"] == 0


async def test_total_provider_failure_is_stale_and_not_ready(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.error = AllProvidersFailed({"adsb.lol": "HTTP 500", "adsb.fi": "circuit open"})
    telemetry = RecordingTelemetry()
    pipeline = build(settings, clock, pool, telemetry)
    before_stale = fresh_count("VOBL", "stale")
    before_fail = metrics.CYCLES.labels("VOBL", "failure")._value.get()

    summary = await pipeline.poll_airport(airports[0])

    assert summary["ok"] is False and "adsb.lol" in summary["error"]
    assert telemetry.sent == []
    assert fresh_count("VOBL", "stale") == before_stale + 1
    assert metrics.CYCLES.labels("VOBL", "failure")._value.get() == before_fail + 1
    assert pipeline.ready() is False


async def test_readiness_expires_without_new_successes(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.result = FetchResult([make_aircraft("a", clock.now)], 0, 0.1, "adsb.lol")
    pipeline = build(settings, clock, pool, RecordingTelemetry())
    await pipeline.poll_airport(airports[0])
    assert pipeline.ready()
    clock.now += 3 * settings.poll_interval + settings.request_timeout + 1
    assert pipeline.ready() is False


async def test_position_age_gauge_grows_when_polling_stops(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.result = FetchResult([make_aircraft("a", clock.now - 1)], 0, 0.1, "adsb.lol")
    pipeline = build(settings, clock, pool, RecordingTelemetry())
    await pipeline.poll_airport(airports[0])
    clock.now += 100
    assert REGISTRY.get_sample_value("skybridge_position_age_seconds", {"airport": "VOBL"}) == 101.0


async def test_telemetry_failure_is_reported_but_cycle_succeeds(settings, airports):
    clock = Clock()
    pool = FakePool()
    pool.result = FetchResult([make_aircraft("a", clock.now)], 0, 0.1, "adsb.lol")
    summary = await build(settings, clock, pool, RecordingTelemetry(ok=False)).poll_airport(airports[0])
    assert summary["ok"] and summary["forwarded"] is False


async def test_poll_all_covers_every_airport(settings):
    clock = Clock()
    pool, telemetry = FakePool(), RecordingTelemetry()
    pool.result = FetchResult([make_aircraft("a", clock.now)], 0, 0.1, "adsb.lol")
    results = await build(settings, clock, pool, telemetry).poll_all()
    assert len(results) == 2
    assert {item[0] for item in telemetry.sent} == {"VOBL", "KJFK"}


async def test_telemetry_client_payload_and_failure_modes(airports):
    seen = {}

    def ok_handler(request):
        seen["body"] = request.read()
        seen["url"] = str(request.url)
        return httpx.Response(200, json={"accepted": 1})

    async with httpx.AsyncClient(transport=httpx.MockTransport(ok_handler)) as client:
        sender = TelemetryClient("http://telemetry.test/", client)
        assert await sender.send(airports[0], "adsb.lol", [make_aircraft("a", 1.0, True)]) is True
    assert seen["url"] == "http://telemetry.test/ingest"
    assert b'"icao":"VOBL"' in seen["body"] and b'"on_ground":true' in seen["body"]

    before = metrics.FORWARD_FAILURES.labels("VOBL")._value.get()
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(400))) as client:
        assert await TelemetryClient("http://t", client).send(airports[0], "x", []) is False

    def broken(request):
        raise httpx.ConnectError("down")

    async with httpx.AsyncClient(transport=httpx.MockTransport(broken)) as client:
        assert await TelemetryClient("http://t", client).send(airports[0], "x", []) is False
    assert metrics.FORWARD_FAILURES.labels("VOBL")._value.get() == before + 2
