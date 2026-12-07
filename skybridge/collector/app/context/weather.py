import asyncio
import logging
import time
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass

import httpx

from app import metrics
from app.config import Airport

log = logging.getLogger("skybridge.weather")

METAR_URL = "https://aviationweather.gov/api/data/metar"
OPEN_METEO_URL = "https://api.open-meteo.com/v1/forecast"
STATUTE_MILE_KM = 1.609344


@dataclass
class Weather:
    icao: str
    source: str
    temp_c: float | None
    wind_dir_deg: float | None
    wind_kt: float | None
    visibility_km: float | None
    pressure_hpa: float | None
    flight_category: str | None
    raw: str | None
    observed_at: float | None
    fetched_at: float


def _num(value) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)


def _visibility_km(value) -> float | None:
    number = _num(value)
    if number is not None:
        return round(number * STATUTE_MILE_KM, 2)
    if isinstance(value, str):
        try:
            return round(float(value.strip().rstrip("+")) * STATUTE_MILE_KM, 2)
        except ValueError:
            return None
    return None


def parse_metar(item: dict, fetched_at: float) -> Weather:
    icao = item.get("icaoId")
    if not isinstance(icao, str) or not icao:
        raise ValueError("METAR record without icaoId")
    return Weather(
        icao=icao,
        source="metar",
        temp_c=_num(item.get("temp")),
        wind_dir_deg=_num(item.get("wdir")),
        wind_kt=_num(item.get("wspd")),
        visibility_km=_visibility_km(item.get("visib")),
        pressure_hpa=_num(item.get("altim")),
        flight_category=item.get("fltCat") if isinstance(item.get("fltCat"), str) else None,
        raw=item.get("rawOb") if isinstance(item.get("rawOb"), str) else None,
        observed_at=_num(item.get("obsTime")),
        fetched_at=fetched_at,
    )


def parse_open_meteo(payload: dict, airport: Airport, fetched_at: float) -> Weather:
    current = payload.get("current")
    if not isinstance(current, dict):
        raise ValueError("Open-Meteo response without current block")
    visibility_m = _num(current.get("visibility"))
    return Weather(
        icao=airport.icao,
        source="open-meteo",
        temp_c=_num(current.get("temperature_2m")),
        wind_dir_deg=_num(current.get("wind_direction_10m")),
        wind_kt=_num(current.get("wind_speed_10m")),
        visibility_km=round(visibility_m / 1000, 2) if visibility_m is not None else None,
        pressure_hpa=_num(current.get("pressure_msl")),
        flight_category=None,
        raw=None,
        observed_at=None,
        fetched_at=fetched_at,
    )


class WeatherService:
    def __init__(
        self,
        airports: tuple[Airport, ...],
        stale_after: float,
        fallback_after: float = 1800.0,
        attempts: int = 2,
        retry_delay: float = 1.0,
        clock: Callable[[], float] = time.time,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ):
        self._airports = airports
        self._stale_after = stale_after
        self._fallback_after = fallback_after
        self._attempts = attempts
        self._retry_delay = retry_delay
        self._clock = clock
        self._sleep = sleep
        self._started = clock()
        self._cache: dict[str, Weather] = {}
        for airport in airports:
            metrics.WEATHER_AGE.labels(airport.icao).set_function(
                lambda icao=airport.icao: (
                    self._clock() - (self._cache[icao].fetched_at if icao in self._cache else self._started)
                )
            )

    async def _fetch_metar(self, client: httpx.AsyncClient) -> list[dict]:
        ids = ",".join(a.icao for a in self._airports)
        for attempt in range(1, self._attempts + 1):
            try:
                response = await client.get(METAR_URL, params={"ids": ids, "format": "json"})
                response.raise_for_status()
                data = response.json()
                if not isinstance(data, list):
                    raise ValueError("METAR response is not a list")
                return data
            except (httpx.HTTPError, ValueError):
                if attempt == self._attempts:
                    raise
                await self._sleep(self._retry_delay)
        return []

    async def _fetch_open_meteo(self, client: httpx.AsyncClient, airport: Airport) -> Weather:
        params = {
            "latitude": airport.lat,
            "longitude": airport.lon,
            "current": "temperature_2m,wind_speed_10m,wind_direction_10m,visibility,pressure_msl",
            "wind_speed_unit": "kn",
        }
        response = await client.get(OPEN_METEO_URL, params=params)
        response.raise_for_status()
        return parse_open_meteo(response.json(), airport, self._clock())

    async def refresh(self, client: httpx.AsyncClient) -> None:
        refreshed: set[str] = set()
        try:
            items = await self._fetch_metar(client)
            now = self._clock()
            wanted = {a.icao for a in self._airports}
            for item in items:
                try:
                    weather = parse_metar(item, now)
                except ValueError:
                    continue
                if weather.icao in wanted:
                    self._cache[weather.icao] = weather
                    refreshed.add(weather.icao)
            metrics.CONTEXT_REFRESH.labels("metar", "ok").inc()
        except (httpx.HTTPError, ValueError) as exc:
            metrics.CONTEXT_REFRESH.labels("metar", "error").inc()
            log.warning("METAR refresh failed: %s", exc)

        for airport in self._airports:
            if airport.icao in refreshed:
                continue
            cached = self._cache.get(airport.icao)
            if cached is not None and self._clock() - cached.fetched_at < self._fallback_after:
                continue
            try:
                self._cache[airport.icao] = await self._fetch_open_meteo(client, airport)
                metrics.CONTEXT_REFRESH.labels("open-meteo", "ok").inc()
            except (httpx.HTTPError, ValueError) as exc:
                metrics.CONTEXT_REFRESH.labels("open-meteo", "error").inc()
                log.warning("Open-Meteo fallback failed for %s: %s", airport.icao, exc)
        self._update_source_gauges()

    def _update_source_gauges(self) -> None:
        for airport in self._airports:
            cached = self._cache.get(airport.icao)
            for source in ("metar", "open-meteo"):
                metrics.WEATHER_SOURCE.labels(airport.icao, source).set(1 if cached and cached.source == source else 0)

    def get(self, icao: str) -> dict | None:
        weather = self._cache.get(icao)
        if weather is None:
            return None
        age = self._clock() - weather.fetched_at
        return {**asdict(weather), "age_seconds": round(age, 1), "stale": age > self._stale_after}
