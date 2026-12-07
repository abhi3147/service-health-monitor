import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["POLLING_ENABLED"] = "false"
os.environ["AIRPORTS_FILE"] = ""

import pytest  # noqa: E402

from app.config import Airport, Settings  # noqa: E402


@pytest.fixture()
def airports():
    return (
        Airport("VOBL", "BLR", "Bengaluru Intl", 13.205, 77.704, 40),
        Airport("KJFK", "JFK", "New York JFK", 40.6398, -73.7789, 40),
    )


@pytest.fixture()
def settings(airports):
    return Settings(
        airports=airports,
        providers=("adsb.lol", "adsb.fi"),
        polling_enabled=False,
        poll_interval=10.0,
        request_timeout=8.0,
        min_request_gap=0.0,
        failure_threshold=2,
        cooldown_seconds=30.0,
        fresh_threshold_seconds=30.0,
        telemetry_url="http://telemetry.test",
        weather_interval=300.0,
        weather_stale_after=7200.0,
        faa_interval=120.0,
        user_agent="test",
    )
