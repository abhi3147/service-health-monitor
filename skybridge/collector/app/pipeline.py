import asyncio
import logging
import time
from collections.abc import Callable

import httpx

from app import metrics
from app.config import Airport, Settings
from app.failover import AllProvidersFailed, ProviderPool
from app.telemetry_client import TelemetryClient

log = logging.getLogger("skybridge.pipeline")


class Pipeline:
    def __init__(
        self,
        settings: Settings,
        pool: ProviderPool,
        telemetry: TelemetryClient,
        client: httpx.AsyncClient,
        clock: Callable[[], float] = time.time,
    ):
        self._settings = settings
        self._pool = pool
        self._telemetry = telemetry
        self._client = client
        self._clock = clock
        self._started = clock()
        self.last_success_at: float | None = None
        self.freshest: dict[str, float] = {}
        self.last_cycle: dict[str, dict] = {}
        for airport in settings.airports:
            metrics.POSITION_AGE.labels(airport.icao).set_function(
                lambda icao=airport.icao: self._clock() - self.freshest.get(icao, self._started)
            )

    @property
    def pool(self) -> ProviderPool:
        return self._pool

    def ready(self) -> bool:
        if self.last_success_at is None:
            return False
        limit = 3 * self._settings.poll_interval + self._settings.request_timeout
        return self._clock() - self.last_success_at <= limit

    async def poll_airport(self, airport: Airport) -> dict:
        try:
            result = await self._pool.fetch(self._client, airport)
        except AllProvidersFailed as exc:
            metrics.CYCLES.labels(airport.icao, "failure").inc()
            metrics.FRESHNESS.labels(airport.icao, "stale").inc()
            summary = {"ok": False, "error": str(exc), "at": self._clock()}
            self.last_cycle[airport.icao] = summary
            log.warning("no provider could serve %s: %s", airport.icao, exc)
            return summary

        now = self._clock()
        aircraft = result.aircraft
        newest = max((item.observed_at for item in aircraft), default=now)
        age = max(0.0, now - newest)
        self.freshest[airport.icao] = newest
        fresh = age <= self._settings.fresh_threshold_seconds
        metrics.CYCLES.labels(airport.icao, "success").inc()
        metrics.FRESHNESS.labels(airport.icao, "fresh" if fresh else "stale").inc()
        metrics.AIRCRAFT.labels(airport.icao).set(len(aircraft))
        self.last_success_at = now

        forwarded = await self._telemetry.send(airport, result.provider, aircraft)
        summary = {
            "ok": True,
            "provider": result.provider,
            "aircraft": len(aircraft),
            "on_ground": sum(1 for item in aircraft if item.on_ground),
            "malformed": result.malformed,
            "freshest_age_seconds": round(age, 1),
            "fresh": fresh,
            "forwarded": forwarded,
            "at": now,
        }
        self.last_cycle[airport.icao] = summary
        return summary

    async def poll_all(self) -> list[dict]:
        return list(await asyncio.gather(*(self.poll_airport(a) for a in self._settings.airports)))

    async def run(self) -> None:
        while True:
            started = time.monotonic()
            try:
                await self.poll_all()
            except asyncio.CancelledError:
                raise
            except Exception:
                log.exception("polling cycle crashed")
            await asyncio.sleep(max(0.5, self._settings.poll_interval - (time.monotonic() - started)))
