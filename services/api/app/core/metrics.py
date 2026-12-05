from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest

CHECKS = Counter("healthmon_checks_total", "Checks executed", ["service", "result"])
LATENCY = Histogram(
    "healthmon_check_latency_seconds",
    "Check latency",
    ["service"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1, 2.5, 5, 10, 30),
)
UP = Gauge("healthmon_service_up", "1 if the last check succeeded", ["service"])
OPEN_INCIDENTS = Gauge("healthmon_open_incidents", "Open incidents", ["service"])
INCIDENTS = Counter("healthmon_incidents_total", "Incidents opened", ["service"])
SLO_TARGET = Gauge("healthmon_slo_target_ratio", "SLO target", ["service"])
SLO_AVAILABILITY = Gauge("healthmon_slo_availability_ratio", "Availability over SLO window", ["service"])
BUDGET_REMAINING = Gauge("healthmon_error_budget_remaining_ratio", "Error budget remaining", ["service"])
BURN_RATE = Gauge("healthmon_error_budget_burn_rate", "Error budget burn rate over SLO window", ["service"])


def record_check(name: str, success: bool, latency_ms: float | None) -> None:
    CHECKS.labels(name, "success" if success else "failure").inc()
    if latency_ms is not None:
        LATENCY.labels(name).observe(latency_ms / 1000.0)
    UP.labels(name).set(1 if success else 0)


def record_slo(name: str, slo: dict) -> None:
    SLO_TARGET.labels(name).set(slo["target"] / 100.0)
    SLO_AVAILABILITY.labels(name).set(slo["availability"])
    BUDGET_REMAINING.labels(name).set(slo["error_budget_remaining"])
    BURN_RATE.labels(name).set(slo["burn_rate"])


def set_incident_state(name: str, open_count: int) -> None:
    OPEN_INCIDENTS.labels(name).set(open_count)


def render() -> tuple[bytes, str]:
    return generate_latest(), CONTENT_TYPE_LATEST
