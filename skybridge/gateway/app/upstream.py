import time

import httpx
from fastapi import HTTPException

from app import metrics


class Upstream:
    def __init__(self, name: str, base_url: str, client: httpx.AsyncClient):
        self.name = name
        self._base_url = base_url
        self._client = client

    async def get(self, path: str, params: dict | None = None):
        started = time.perf_counter()
        try:
            response = await self._client.get(f"{self._base_url}{path}", params=params)
        except httpx.TimeoutException:
            self._record("timeout", started)
            raise HTTPException(status_code=504, detail=f"{self.name} timed out") from None
        except httpx.HTTPError:
            self._record("error", started)
            raise HTTPException(status_code=502, detail=f"{self.name} unreachable") from None
        if response.status_code == 404:
            self._record("not_found", started)
            raise HTTPException(status_code=404, detail="not found")
        if response.status_code != 200:
            self._record("error", started)
            raise HTTPException(status_code=502, detail=f"{self.name} returned {response.status_code}")
        try:
            body = response.json()
        except ValueError:
            self._record("error", started)
            raise HTTPException(status_code=502, detail=f"{self.name} returned invalid JSON") from None
        self._record("ok", started)
        return body

    def _record(self, outcome: str, started: float) -> None:
        metrics.UPSTREAM_REQUESTS.labels(self.name, outcome).inc()
        metrics.UPSTREAM_LATENCY.labels(self.name).observe(time.perf_counter() - started)
