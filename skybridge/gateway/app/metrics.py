from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest

REQUESTS = Counter("gateway_requests_total", "Requests handled by the gateway", ["route", "method", "status"])
LATENCY = Histogram(
    "gateway_request_duration_seconds",
    "Gateway request latency",
    ["route"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
UPSTREAM_REQUESTS = Counter("gateway_upstream_requests_total", "Calls to upstream services", ["upstream", "outcome"])
UPSTREAM_LATENCY = Histogram(
    "gateway_upstream_duration_seconds",
    "Upstream call latency",
    ["upstream"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5),
)
AUTH_FAILURES = Counter("gateway_auth_failures_total", "Rejected API keys", ["reason"])
RATE_LIMITED = Counter("gateway_rate_limited_total", "Requests rejected by the rate limiter", ["client"])
DEGRADED = Counter(
    "gateway_degraded_responses_total", "Aggregated responses served with a missing upstream", ["missing"]
)


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
