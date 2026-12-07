from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

PROVIDER_REQUESTS = Counter(
    "skybridge_provider_requests_total", "Requests to upstream data providers", ["provider", "outcome"]
)
PROVIDER_LATENCY = Histogram(
    "skybridge_provider_latency_seconds",
    "Upstream provider latency",
    ["provider"],
    buckets=(0.05, 0.1, 0.25, 0.5, 1, 2, 4, 8),
)
PROVIDER_UP = Gauge("skybridge_provider_up", "1 if the last request to the provider succeeded", ["provider"])
CIRCUIT_OPEN = Gauge("skybridge_provider_circuit_open", "1 if the provider circuit breaker is not closed", ["provider"])
ACTIVE_PROVIDER = Gauge("skybridge_active_provider", "1 for the provider currently serving data", ["provider"])
FAILOVERS = Counter("skybridge_failovers_total", "Switches between providers", ["from_provider", "to_provider"])
MALFORMED = Counter("skybridge_malformed_records_total", "Records skipped because they were malformed", ["provider"])

CYCLES = Counter("skybridge_poll_cycles_total", "Polling cycles", ["airport", "result"])
FRESHNESS = Counter(
    "skybridge_freshness_cycles_total",
    "Polling cycles judged fresh or stale for the freshness SLO",
    ["airport", "result"],
)
AIRCRAFT = Gauge("skybridge_aircraft_observed", "Aircraft returned by the last successful poll", ["airport"])
POSITION_AGE = Gauge("skybridge_position_age_seconds", "Age of the freshest position report", ["airport"])
FORWARD_FAILURES = Counter(
    "skybridge_telemetry_forward_failures_total", "Batches the telemetry service did not accept", ["airport"]
)

CONTEXT_REFRESH = Counter("skybridge_context_refresh_total", "Weather and delay refreshes", ["source", "outcome"])
WEATHER_AGE = Gauge("skybridge_weather_age_seconds", "Age of the cached weather for the airport", ["airport"])
WEATHER_SOURCE = Gauge("skybridge_weather_source", "1 for the source of the cached weather", ["airport", "source"])


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
