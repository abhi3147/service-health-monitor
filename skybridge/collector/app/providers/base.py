import asyncio
import json
import time

import httpx

from app.config import Airport
from app.models import FetchResult
from app.providers.parse import parse_records


class ProviderError(Exception):
    pass


class PointProvider:
    name = ""
    list_key = ""

    def __init__(self, min_gap: float = 1.2):
        self._min_gap = min_gap
        self._lock = asyncio.Lock()
        self._last_request = 0.0

    def url(self, airport: Airport) -> str:
        raise NotImplementedError

    async def _respect_rate_limit(self) -> None:
        async with self._lock:
            wait = self._min_gap - (time.monotonic() - self._last_request)
            if wait > 0:
                await asyncio.sleep(wait)
            self._last_request = time.monotonic()

    async def fetch(self, client: httpx.AsyncClient, airport: Airport) -> FetchResult:
        await self._respect_rate_limit()
        started = time.monotonic()
        try:
            response = await client.get(self.url(airport))
        except httpx.HTTPError as exc:
            raise ProviderError(f"{type(exc).__name__}: {exc}") from exc
        received_at = time.time()
        latency = time.monotonic() - started
        if response.status_code != 200:
            raise ProviderError(f"HTTP {response.status_code}")
        try:
            payload = json.loads(response.text)
        except ValueError as exc:
            raise ProviderError("response is not valid JSON") from exc
        if not isinstance(payload, dict) or self.list_key not in payload:
            raise ProviderError(f"unexpected payload, no '{self.list_key}' key")
        records = payload.get(self.list_key)
        if records is not None and not isinstance(records, list):
            raise ProviderError(f"'{self.list_key}' is not a list")
        aircraft, malformed = parse_records(records, received_at, self.name)
        return FetchResult(aircraft=aircraft, malformed=malformed, latency_s=latency, provider=self.name)
