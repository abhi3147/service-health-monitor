import logging

import httpx

from app import metrics
from app.config import Airport
from app.models import Aircraft

log = logging.getLogger("skybridge.telemetry")


class TelemetryClient:
    def __init__(self, base_url: str, client: httpx.AsyncClient, timeout: float = 3.0):
        self._url = base_url.rstrip("/") + "/ingest"
        self._client = client
        self._timeout = timeout

    async def send(self, airport: Airport, source: str, aircraft: list[Aircraft]) -> bool:
        payload = {
            "airport": {"icao": airport.icao, "lat": airport.lat, "lon": airport.lon},
            "source": source,
            "aircraft": [item.to_dict() for item in aircraft],
        }
        try:
            response = await self._client.post(self._url, json=payload, timeout=self._timeout)
        except httpx.HTTPError as exc:
            log.warning("telemetry unreachable: %s", exc)
            metrics.FORWARD_FAILURES.labels(airport.icao).inc()
            return False
        if response.status_code != 200:
            log.warning("telemetry rejected batch: HTTP %s", response.status_code)
            metrics.FORWARD_FAILURES.labels(airport.icao).inc()
            return False
        return True
