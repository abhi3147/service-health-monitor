import json
import sys
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
_id = 0


def panel(kind, title, expr, x, y, w, h, unit=None, legend="{{airport}}", defaults=None, options=None):
    global _id
    _id += 1
    base = {"unit": unit} if unit else {}
    base.update(defaults or {})
    return {
        "id": _id,
        "type": kind,
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [{"datasource": DS, "expr": expr, "legendFormat": legend, "refId": "A"}],
        "fieldConfig": {"defaults": base, "overrides": []},
        "options": options or {},
    }


def steps(*pairs):
    return {"thresholds": {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in pairs]}}


panels = [
    panel(
        "stat", "Active provider", "skybridge_active_provider == 1", 0, 0, 6, 4, legend="{{provider}}",
        options={"colorMode": "background", "textMode": "name", "reduceOptions": {"calcs": ["lastNotNull"]}},
        defaults=steps(("blue", None)),
    ),
    panel(
        "stat", "Freshness (1h)", "skybridge:freshness_ratio:1h", 6, 0, 6, 4, unit="percentunit",
        defaults={"decimals": 2, "min": 0, "max": 1, **steps(("red", None), ("orange", 0.95), ("green", 0.99))},
        options={"colorMode": "value", "textMode": "value_and_name"},
    ),
    panel(
        "stat", "Aircraft in range", "skybridge_aircraft_observed", 12, 0, 6, 4,
        options={"colorMode": "none", "textMode": "value_and_name"},
    ),
    panel(
        "stat", "Tracked by C++ service", "telemetry_tracked_aircraft", 18, 0, 6, 4,
        options={"colorMode": "none", "textMode": "value_and_name"},
    ),
    panel(
        "timeseries", "Position age", "skybridge_position_age_seconds", 0, 4, 12, 8, unit="s",
        defaults=steps(("green", None), ("red", 30)),
    ),
    panel("timeseries", "Freshness burn rate (1h)", "skybridge:freshness_burn_rate:1h", 12, 4, 12, 8),
    panel(
        "timeseries", "Provider up", "skybridge_provider_up", 0, 12, 8, 8, legend="{{provider}}",
        defaults={"min": 0, "max": 1},
    ),
    panel(
        "timeseries", "Circuit breaker open", "skybridge_provider_circuit_open", 8, 12, 8, 8, legend="{{provider}}",
        defaults={"min": 0, "max": 1},
    ),
    panel(
        "timeseries", "Provider latency p95", "histogram_quantile(0.95, sum by (le, provider) (rate(skybridge_provider_latency_seconds_bucket[5m])))",
        16, 12, 8, 8, unit="s", legend="{{provider}}",
    ),
    panel(
        "timeseries", "Failovers", "sum by (from_provider, to_provider) (increase(skybridge_failovers_total[1h]))",
        0, 20, 8, 7, legend="{{from_provider}} to {{to_provider}}",
    ),
    panel(
        "timeseries", "Provider request outcomes", "sum by (provider, outcome) (rate(skybridge_provider_requests_total[5m]))",
        8, 20, 8, 7, unit="ops", legend="{{provider}} {{outcome}}",
    ),
    panel(
        "timeseries", "Malformed records", "sum by (provider) (rate(skybridge_malformed_records_total[5m]))",
        16, 20, 8, 7, unit="ops", legend="{{provider}}",
    ),
    panel(
        "timeseries", "Aircraft by flight phase", "telemetry_aircraft_by_phase", 0, 27, 12, 8,
        legend="{{airport}} {{phase}}",
    ),
    panel(
        "timeseries", "Arrival and departure events (1h)", "sum by (airport, type) (increase(telemetry_events_total[1h]))",
        12, 27, 12, 8, legend="{{airport}} {{type}}",
    ),
    panel(
        "timeseries", "Weather age", "skybridge_weather_age_seconds", 0, 35, 12, 7, unit="s",
    ),
    panel(
        "timeseries", "Telemetry ingest age", "telemetry_last_ingest_age_seconds", 12, 35, 12, 7, unit="s", legend="ingest",
    ),
    panel(
        "timeseries", "Gateway requests by status", "sum by (status) (rate(gateway_requests_total[5m]))",
        0, 42, 8, 8, unit="ops", legend="{{status}}",
    ),
    panel(
        "timeseries", "Gateway latency p95", "skybridge:gateway_latency_p95_seconds:5m", 8, 42, 8, 8, unit="s",
        legend="p95",
    ),
    panel(
        "timeseries", "Gateway upstream outcomes", "sum by (upstream, outcome) (rate(gateway_upstream_requests_total[5m]))",
        16, 42, 8, 8, unit="ops", legend="{{upstream}} {{outcome}}",
    ),
    panel(
        "timeseries", "Auth failures and rate limiting",
        "sum by (reason) (rate(gateway_auth_failures_total[5m])) or sum(rate(gateway_rate_limited_total[5m]))",
        0, 50, 12, 7, unit="ops", legend="{{reason}}",
    ),
    panel(
        "timeseries", "Degraded responses", "sum by (missing) (increase(gateway_degraded_responses_total[1h]))",
        12, 50, 12, 7, legend="missing {{missing}}",
    ),
]

dashboard = {
    "uid": "skybridge-ops",
    "title": "SkyBridge Operations",
    "tags": ["skybridge"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "15s",
    "time": {"from": "now-1h", "to": "now"},
    "templating": {"list": []},
    "panels": panels,
}

out = Path(sys.argv[1] if len(sys.argv) > 1 else "skybridge/monitoring/dashboards/skybridge.json")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(dashboard, indent=2) + "\n")
print(f"wrote {out}")
