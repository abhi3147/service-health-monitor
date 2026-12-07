import os
from dataclasses import dataclass
from functools import lru_cache


@dataclass(frozen=True)
class Settings:
    collector_url: str
    telemetry_url: str
    api_keys: dict[str, str]
    rate_limit_rps: float
    rate_limit_burst: int
    upstream_timeout: float


def parse_api_keys(raw: str) -> dict[str, str]:
    keys: dict[str, str] = {}
    for item in raw.split(","):
        item = item.strip()
        if not item:
            continue
        client, _, key = item.partition(":")
        if not client or not key:
            raise ValueError(f"invalid API key entry: {client!r}")
        keys[key] = client
    return keys


@lru_cache
def get_settings() -> Settings:
    return Settings(
        collector_url=os.getenv("COLLECTOR_URL", "http://collector:8100").rstrip("/"),
        telemetry_url=os.getenv("TELEMETRY_URL", "http://telemetry:8200").rstrip("/"),
        api_keys=parse_api_keys(os.getenv("GATEWAY_API_KEYS", "demo:demo-key")),
        rate_limit_rps=float(os.getenv("RATE_LIMIT_RPS", "5")),
        rate_limit_burst=int(os.getenv("RATE_LIMIT_BURST", "20")),
        upstream_timeout=float(os.getenv("UPSTREAM_TIMEOUT", "4")),
    )
