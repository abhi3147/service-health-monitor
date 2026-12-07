import time
from collections.abc import Callable


class TokenBucketLimiter:
    def __init__(self, rate: float, burst: int, clock: Callable[[], float] = time.monotonic):
        self._rate = rate
        self._burst = float(burst)
        self._clock = clock
        self._buckets: dict[str, tuple[float, float]] = {}

    def allow(self, client: str) -> tuple[bool, float]:
        now = self._clock()
        tokens, updated = self._buckets.get(client, (self._burst, now))
        tokens = min(self._burst, tokens + (now - updated) * self._rate)
        if tokens >= 1:
            self._buckets[client] = (tokens - 1, now)
            return True, 0.0
        self._buckets[client] = (tokens, now)
        return False, (1 - tokens) / self._rate if self._rate > 0 else 60.0
