import logging
import time
from collections.abc import Callable

import httpx

from app import metrics
from app.config import Airport
from app.models import FetchResult
from app.providers.base import PointProvider, ProviderError

log = logging.getLogger("skybridge.failover")


class AllProvidersFailed(Exception):
    def __init__(self, errors: dict[str, str]):
        self.errors = errors
        super().__init__("; ".join(f"{name}: {error}" for name, error in errors.items()))


class CircuitBreaker:
    def __init__(self, failure_threshold: int, cooldown: float, clock: Callable[[], float] = time.monotonic):
        self._threshold = failure_threshold
        self._cooldown = cooldown
        self._clock = clock
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def state(self) -> str:
        if self._opened_at is None:
            return "closed"
        if self._clock() - self._opened_at >= self._cooldown:
            return "half_open"
        return "open"

    @property
    def failures(self) -> int:
        return self._failures

    def allow(self) -> bool:
        return self.state != "open"

    def record_success(self) -> None:
        self._failures = 0
        self._opened_at = None

    def record_failure(self) -> None:
        self._failures += 1
        if self._opened_at is not None or self._failures >= self._threshold:
            self._opened_at = self._clock()


class ProviderPool:
    def __init__(
        self,
        providers: list[PointProvider],
        failure_threshold: int,
        cooldown: float,
        clock: Callable[[], float] = time.monotonic,
        wall_clock: Callable[[], float] = time.time,
    ):
        self._providers = providers
        self._breakers = {p.name: CircuitBreaker(failure_threshold, cooldown, clock) for p in providers}
        self._wall_clock = wall_clock
        self._active: str | None = None
        self.last_success: dict[str, float] = {}
        self.last_error: dict[str, str] = {}
        for provider in providers:
            metrics.PROVIDER_UP.labels(provider.name).set(0)
            metrics.CIRCUIT_OPEN.labels(provider.name).set(0)
            metrics.ACTIVE_PROVIDER.labels(provider.name).set(0)

    async def fetch(self, client: httpx.AsyncClient, airport: Airport) -> FetchResult:
        errors: dict[str, str] = {}
        for provider in self._providers:
            breaker = self._breakers[provider.name]
            if not breaker.allow():
                errors[provider.name] = "circuit open"
                metrics.PROVIDER_REQUESTS.labels(provider.name, "skipped").inc()
                continue
            try:
                result = await provider.fetch(client, airport)
            except ProviderError as exc:
                self._on_failure(provider.name, str(exc), breaker)
                errors[provider.name] = str(exc)
                continue
            except Exception as exc:
                message = f"{type(exc).__name__}: {exc}"
                self._on_failure(provider.name, message, breaker)
                errors[provider.name] = message
                continue
            self._on_success(provider.name, result, breaker)
            return result
        raise AllProvidersFailed(errors)

    def _on_success(self, name: str, result: FetchResult, breaker: CircuitBreaker) -> None:
        breaker.record_success()
        self.last_success[name] = self._wall_clock()
        metrics.PROVIDER_REQUESTS.labels(name, "ok").inc()
        metrics.PROVIDER_LATENCY.labels(name).observe(result.latency_s)
        metrics.PROVIDER_UP.labels(name).set(1)
        metrics.CIRCUIT_OPEN.labels(name).set(0)
        if result.malformed:
            metrics.MALFORMED.labels(name).inc(result.malformed)
        if self._active != name:
            if self._active is not None:
                log.warning("switching provider %s -> %s", self._active, name)
                metrics.FAILOVERS.labels(self._active, name).inc()
            for provider in self._providers:
                metrics.ACTIVE_PROVIDER.labels(provider.name).set(1 if provider.name == name else 0)
            self._active = name

    def _on_failure(self, name: str, message: str, breaker: CircuitBreaker) -> None:
        breaker.record_failure()
        self.last_error[name] = message
        metrics.PROVIDER_REQUESTS.labels(name, "error").inc()
        metrics.PROVIDER_UP.labels(name).set(0)
        metrics.CIRCUIT_OPEN.labels(name).set(0 if breaker.state == "closed" else 1)
        log.warning("provider %s failed: %s", name, message)

    @property
    def active(self) -> str | None:
        return self._active

    def status(self) -> list[dict]:
        now = self._wall_clock()
        items = []
        for provider in self._providers:
            breaker = self._breakers[provider.name]
            last_ok = self.last_success.get(provider.name)
            items.append(
                {
                    "provider": provider.name,
                    "circuit": breaker.state,
                    "consecutive_failures": breaker.failures,
                    "last_success_age_seconds": round(now - last_ok, 1) if last_ok else None,
                    "last_error": self.last_error.get(provider.name),
                    "active": provider.name == self._active,
                }
            )
        return items
