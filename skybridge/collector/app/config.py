import json
import os
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path


@dataclass(frozen=True)
class Airport:
    icao: str
    iata: str
    name: str
    lat: float
    lon: float
    radius_nm: int = 40


DEFAULT_AIRPORTS = (
    Airport("VOBL", "BLR", "Bengaluru Intl", 13.205, 77.704, 40),
    Airport("KJFK", "JFK", "New York JFK", 40.6398, -73.7789, 40),
)


@dataclass(frozen=True)
class Settings:
    airports: tuple[Airport, ...]
    providers: tuple[str, ...]
    polling_enabled: bool
    poll_interval: float
    request_timeout: float
    min_request_gap: float
    failure_threshold: int
    cooldown_seconds: float
    fresh_threshold_seconds: float
    telemetry_url: str
    weather_interval: float
    weather_stale_after: float
    faa_interval: float
    user_agent: str


def load_airports(path: str) -> tuple[Airport, ...]:
    file = Path(path)
    if not path or not file.is_file():
        return DEFAULT_AIRPORTS
    items = json.loads(file.read_text(encoding="utf-8"))
    return tuple(
        Airport(
            icao=item["icao"],
            iata=item.get("iata", ""),
            name=item.get("name", item["icao"]),
            lat=float(item["lat"]),
            lon=float(item["lon"]),
            radius_nm=int(item.get("radius_nm", 40)),
        )
        for item in items
    )


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in ("1", "true", "yes", "on")


@lru_cache
def get_settings() -> Settings:
    return Settings(
        airports=load_airports(os.getenv("AIRPORTS_FILE", "/srv/config/airports.json")),
        providers=tuple(p.strip() for p in os.getenv("PROVIDERS", "adsb.lol,adsb.fi").split(",") if p.strip()),
        polling_enabled=_bool("POLLING_ENABLED", True),
        poll_interval=float(os.getenv("POLL_INTERVAL", "10")),
        request_timeout=float(os.getenv("REQUEST_TIMEOUT", "8")),
        min_request_gap=float(os.getenv("MIN_REQUEST_GAP", "1.2")),
        failure_threshold=int(os.getenv("FAILURE_THRESHOLD", "3")),
        cooldown_seconds=float(os.getenv("COOLDOWN_SECONDS", "30")),
        fresh_threshold_seconds=float(os.getenv("FRESH_THRESHOLD_SECONDS", "30")),
        telemetry_url=os.getenv("TELEMETRY_URL", "http://telemetry:8200"),
        weather_interval=float(os.getenv("WEATHER_INTERVAL", "300")),
        weather_stale_after=float(os.getenv("WEATHER_STALE_AFTER", "7200")),
        faa_interval=float(os.getenv("FAA_INTERVAL", "120")),
        user_agent=os.getenv("USER_AGENT", "skybridge-collector/1.0 (portfolio project; non-commercial)"),
    )
