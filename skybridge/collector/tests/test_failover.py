import pytest

from app import metrics
from app.failover import AllProvidersFailed, CircuitBreaker, ProviderPool
from app.models import FetchResult
from app.providers.base import ProviderError


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class FakeProvider:
    def __init__(self, name):
        self.name = name
        self.fail = False
        self.calls = 0

    async def fetch(self, client, airport):
        self.calls += 1
        if self.fail:
            raise ProviderError("HTTP 500")
        return FetchResult(aircraft=[], malformed=2, latency_s=0.1, provider=self.name)


def counter_value(counter, **labels):
    return counter.labels(**labels)._value.get()


def gauge_value(gauge, **labels):
    return gauge.labels(**labels)._value.get()


def test_breaker_opens_after_threshold_and_half_opens_after_cooldown():
    clock = Clock()
    breaker = CircuitBreaker(failure_threshold=3, cooldown=30, clock=clock)
    assert breaker.state == "closed"
    breaker.record_failure()
    breaker.record_failure()
    assert breaker.state == "closed" and breaker.allow()
    breaker.record_failure()
    assert breaker.state == "open" and not breaker.allow()
    clock.now += 31
    assert breaker.state == "half_open" and breaker.allow()
    breaker.record_failure()
    assert breaker.state == "open"
    clock.now += 31
    breaker.record_success()
    assert breaker.state == "closed" and breaker.failures == 0


async def test_uses_first_provider_when_healthy(airports):
    primary, secondary = FakeProvider("t1-primary"), FakeProvider("t1-secondary")
    pool = ProviderPool([primary, secondary], failure_threshold=2, cooldown=30, clock=Clock())
    result = await pool.fetch(None, airports[0])
    assert result.provider == "t1-primary"
    assert secondary.calls == 0
    assert pool.active == "t1-primary"
    assert counter_value(metrics.MALFORMED, provider="t1-primary") == 2


async def test_fails_over_then_skips_open_circuit_then_recovers(airports):
    clock = Clock()
    primary, secondary = FakeProvider("t2-primary"), FakeProvider("t2-secondary")
    pool = ProviderPool([primary, secondary], failure_threshold=2, cooldown=30, clock=clock, wall_clock=clock)

    await pool.fetch(None, airports[0])
    primary.fail = True
    first = await pool.fetch(None, airports[0])
    assert first.provider == "t2-secondary"
    assert counter_value(metrics.FAILOVERS, from_provider="t2-primary", to_provider="t2-secondary") == 1
    assert gauge_value(metrics.ACTIVE_PROVIDER, provider="t2-secondary") == 1
    assert gauge_value(metrics.ACTIVE_PROVIDER, provider="t2-primary") == 0

    await pool.fetch(None, airports[0])
    assert gauge_value(metrics.CIRCUIT_OPEN, provider="t2-primary") == 1
    calls_before = primary.calls
    await pool.fetch(None, airports[0])
    assert primary.calls == calls_before
    assert counter_value(metrics.PROVIDER_REQUESTS, provider="t2-primary", outcome="skipped") == 1

    primary.fail = False
    clock.now += 31
    recovered = await pool.fetch(None, airports[0])
    assert recovered.provider == "t2-primary"
    assert counter_value(metrics.FAILOVERS, from_provider="t2-secondary", to_provider="t2-primary") == 1
    assert gauge_value(metrics.CIRCUIT_OPEN, provider="t2-primary") == 0
    assert gauge_value(metrics.PROVIDER_UP, provider="t2-primary") == 1


async def test_raises_when_every_provider_fails(airports):
    a, b = FakeProvider("t3-a"), FakeProvider("t3-b")
    a.fail = b.fail = True
    pool = ProviderPool([a, b], failure_threshold=2, cooldown=30, clock=Clock())
    with pytest.raises(AllProvidersFailed) as error:
        await pool.fetch(None, airports[0])
    assert set(error.value.errors) == {"t3-a", "t3-b"}
    assert pool.active is None


async def test_unexpected_exceptions_count_as_failures(airports):
    class Exploding(FakeProvider):
        async def fetch(self, client, airport):
            raise RuntimeError("boom")

    pool = ProviderPool([Exploding("t4-bad"), FakeProvider("t4-good")], failure_threshold=2, cooldown=30, clock=Clock())
    result = await pool.fetch(None, airports[0])
    assert result.provider == "t4-good"
    assert "RuntimeError" in pool.last_error["t4-bad"]


async def test_status_reports_circuit_and_last_success(airports):
    clock = Clock()
    provider = FakeProvider("t5-only")
    pool = ProviderPool([provider], failure_threshold=2, cooldown=30, clock=clock, wall_clock=clock)
    await pool.fetch(None, airports[0])
    clock.now += 12
    status = pool.status()[0]
    assert status["provider"] == "t5-only"
    assert status["circuit"] == "closed"
    assert status["active"] is True
    assert status["last_success_age_seconds"] == 12.0
