import logging
import time
from collections.abc import Callable

import httpx

from app import metrics
from app.config import Airport

log = logging.getLogger("skybridge.faa")

FAA_URL = "https://external-api.faa.gov/asws/api/airport/delays"

SECTIONS = (
    ("GroundDelays", "groundDelay", "ground_delay", ("avgTime",)),
    ("GroundStops", "groundStop", "ground_stop", ("endTime",)),
    ("ArriveDepartDelays", "arriveDepart", "arrival_departure_delay", ("minTime", "maxTime")),
    ("Closures", "closure", "closure", ("reopen",)),
)


def _as_list(value) -> list:
    if value is None:
        return []
    return value if isinstance(value, list) else [value]


def parse_delays(payload: dict) -> dict[str, list[dict]]:
    if not isinstance(payload, dict):
        raise ValueError("FAA response is not an object")
    delays: dict[str, list[dict]] = {}
    for section, key, event_type, detail_keys in SECTIONS:
        block = payload.get(section)
        if not isinstance(block, dict):
            continue
        for entry in _as_list(block.get(key)):
            if not isinstance(entry, dict) or not isinstance(entry.get("airport"), str):
                continue
            event = {"type": event_type, "reason": entry.get("reason")}
            for detail in detail_keys:
                event[detail] = entry.get(detail)
            delays.setdefault(entry["airport"].upper(), []).append(event)
    return delays


class FaaService:
    def __init__(self, airports: tuple[Airport, ...], clock: Callable[[], float] = time.time):
        self._airports = airports
        self._clock = clock
        self._delays: dict[str, list[dict]] = {}
        self._fetched_at: float | None = None

    @property
    def relevant(self) -> bool:
        return any(a.icao.startswith("K") for a in self._airports)

    async def refresh(self, client: httpx.AsyncClient) -> None:
        if not self.relevant:
            return
        try:
            response = await client.get(FAA_URL)
            response.raise_for_status()
            self._delays = parse_delays(response.json())
            self._fetched_at = self._clock()
            metrics.CONTEXT_REFRESH.labels("faa", "ok").inc()
        except (httpx.HTTPError, ValueError) as exc:
            metrics.CONTEXT_REFRESH.labels("faa", "error").inc()
            log.warning("FAA refresh failed: %s", exc)

    def get(self, airport: Airport) -> dict:
        if not airport.icao.startswith("K"):
            return {"covered": False}
        events = self._delays.get(airport.iata.upper(), []) if airport.iata else []
        age = round(self._clock() - self._fetched_at, 1) if self._fetched_at else None
        return {"covered": True, "delayed": bool(events), "events": events, "age_seconds": age}
