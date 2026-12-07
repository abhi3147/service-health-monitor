import httpx
import pytest

from app import metrics
from app.context.faa import FaaService, parse_delays
from app.context.weather import WeatherService, parse_metar, parse_open_meteo
from tests.samples import FAA_PAYLOAD, METAR_PAYLOAD, OPEN_METEO_PAYLOAD


class Clock:
    def __init__(self, now=1_000_000.0):
        self.now = now

    def __call__(self):
        return self.now


async def no_sleep(_):
    return None


def test_parse_metar_converts_units_and_handles_variable_wind():
    bangalore = parse_metar(METAR_PAYLOAD[0], 5.0)
    assert bangalore.source == "metar"
    assert bangalore.temp_c == 18.0
    assert bangalore.wind_dir_deg == 80.0
    assert bangalore.visibility_km == pytest.approx(6.0, abs=0.05)
    assert bangalore.pressure_hpa == 1019.0
    assert bangalore.flight_category == "MVFR"

    jfk = parse_metar(METAR_PAYLOAD[1], 5.0)
    assert jfk.wind_dir_deg is None
    assert jfk.visibility_km == pytest.approx(16.09, abs=0.01)


def test_parse_metar_requires_station():
    with pytest.raises(ValueError):
        parse_metar({"temp": 10}, 0.0)


def test_parse_open_meteo(airports):
    weather = parse_open_meteo(OPEN_METEO_PAYLOAD, airports[0], 9.0)
    assert weather.source == "open-meteo"
    assert weather.visibility_km == 8.0
    assert weather.pressure_hpa == 1018.6
    assert weather.flight_category is None
    with pytest.raises(ValueError):
        parse_open_meteo({}, airports[0], 0.0)


async def test_refresh_uses_metar_when_available(airports):
    clock = Clock()
    requested = []

    def handler(request):
        requested.append(request.url.host)
        return httpx.Response(200, json=METAR_PAYLOAD)

    service = WeatherService(airports, stale_after=7200, clock=clock, sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await service.refresh(client)
    assert requested == ["aviationweather.gov"]
    bangalore = service.get("VOBL")
    assert bangalore["source"] == "metar" and bangalore["stale"] is False
    assert metrics.WEATHER_SOURCE.labels("VOBL", "metar")._value.get() == 1


async def test_metar_retry_then_success(airports):
    clock = Clock()
    attempts = {"n": 0}

    def handler(request):
        attempts["n"] += 1
        if attempts["n"] == 1:
            return httpx.Response(504, text="Gateway Time-out")
        return httpx.Response(200, json=METAR_PAYLOAD)

    service = WeatherService(airports, stale_after=7200, clock=clock, sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await service.refresh(client)
    assert attempts["n"] == 2
    assert service.get("VOBL")["source"] == "metar"


async def test_falls_back_to_open_meteo_when_metar_is_down(airports):
    clock = Clock()

    def handler(request):
        if request.url.host == "aviationweather.gov":
            return httpx.Response(504)
        return httpx.Response(200, json=OPEN_METEO_PAYLOAD)

    service = WeatherService(airports, stale_after=7200, clock=clock, sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await service.refresh(client)
    assert service.get("VOBL")["source"] == "open-meteo"
    assert metrics.WEATHER_SOURCE.labels("VOBL", "open-meteo")._value.get() == 1


async def test_recent_cached_metar_is_kept_during_an_outage_and_marked_stale_later(airports):
    clock = Clock()
    state = {"metar_up": True}

    def handler(request):
        if request.url.host == "aviationweather.gov":
            return httpx.Response(200, json=METAR_PAYLOAD) if state["metar_up"] else httpx.Response(504)
        return httpx.Response(200, json=OPEN_METEO_PAYLOAD)

    service = WeatherService(airports, stale_after=3600, fallback_after=1800, clock=clock, sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
        await service.refresh(client)
        state["metar_up"] = False
        clock.now += 600
        await service.refresh(client)
        assert service.get("VOBL")["source"] == "metar"
        clock.now += 2000
        await service.refresh(client)
    assert service.get("VOBL")["source"] == "open-meteo"
    clock.now += 4000
    assert service.get("VOBL")["stale"] is True


async def test_total_weather_outage_leaves_cache_empty(airports):
    service = WeatherService(airports, stale_after=7200, clock=Clock(), sleep=no_sleep)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(503))) as client:
        await service.refresh(client)
    assert service.get("VOBL") is None


def test_parse_faa_handles_lists_and_single_objects():
    delays = parse_delays(FAA_PAYLOAD)
    assert delays["DCA"][0] == {"type": "ground_delay", "reason": "low ceilings", "avgTime": "44 minutes"}
    assert delays["LAS"][0]["type"] == "ground_stop"
    assert delays["JFK"][0]["maxTime"] == "30 minutes"
    assert delays["SNA"][0]["type"] == "closure"
    with pytest.raises(ValueError):
        parse_delays([])


async def test_faa_service_reports_delays_only_for_us_airports(airports):
    clock = Clock()
    service = FaaService(airports, clock=clock)
    assert service.get(airports[1]) == {"covered": True, "delayed": False, "events": [], "age_seconds": None}
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=FAA_PAYLOAD))
    ) as client:
        await service.refresh(client)
    clock.now += 30
    jfk = service.get(airports[1])
    assert jfk["delayed"] is True and jfk["age_seconds"] == 30.0
    assert service.get(airports[0]) == {"covered": False}


async def test_faa_failure_keeps_previous_data(airports):
    service = FaaService(airports, clock=Clock())
    async with httpx.AsyncClient(
        transport=httpx.MockTransport(lambda r: httpx.Response(200, json=FAA_PAYLOAD))
    ) as client:
        await service.refresh(client)
    async with httpx.AsyncClient(transport=httpx.MockTransport(lambda r: httpx.Response(500))) as client:
        await service.refresh(client)
    assert service.get(airports[1])["delayed"] is True
