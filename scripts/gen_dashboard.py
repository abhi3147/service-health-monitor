import json
import sys
from pathlib import Path

DS = {"type": "prometheus", "uid": "prometheus"}
_id = 0


def target(expr, legend="{{service}}"):
    return {"datasource": DS, "expr": expr, "legendFormat": legend, "refId": "A"}


def panel(kind, title, expr, x, y, w, h, unit=None, extra=None, legend="{{service}}"):
    global _id
    _id += 1
    defaults = {"unit": unit} if unit else {}
    p = {
        "id": _id,
        "type": kind,
        "title": title,
        "datasource": DS,
        "gridPos": {"x": x, "y": y, "w": w, "h": h},
        "targets": [target(expr, legend)],
        "fieldConfig": {"defaults": defaults, "overrides": []},
        "options": {},
    }
    for key, value in (extra or {}).items():
        if key == "defaults":
            p["fieldConfig"]["defaults"].update(value)
        else:
            p[key] = value
    return p


def thresholds(*steps):
    return {"thresholds": {"mode": "absolute", "steps": [{"color": c, "value": v} for c, v in steps]}}


panels = [
    panel(
        "stat", "Service status", "healthmon_service_up", 0, 0, 8, 5,
        extra={
            "defaults": {
                **thresholds(("red", None), ("green", 1)),
                "mappings": [{"type": "value", "options": {"0": {"text": "DOWN"}, "1": {"text": "UP"}}}],
            },
            "options": {"colorMode": "background", "textMode": "value_and_name"},
        },
    ),
    panel(
        "stat", "Availability (SLO window)", "healthmon_slo_availability_ratio", 8, 0, 8, 5, unit="percentunit",
        extra={
            "defaults": {"decimals": 3, **thresholds(("red", None), ("orange", 0.99), ("green", 0.999))},
            "options": {"colorMode": "value", "textMode": "value_and_name"},
        },
    ),
    panel(
        "gauge", "Error budget remaining", "healthmon_error_budget_remaining_ratio", 16, 0, 8, 5, unit="percentunit",
        extra={"defaults": {"min": 0, "max": 1, **thresholds(("red", None), ("orange", 0.25), ("green", 0.5))}},
    ),
    panel("timeseries", "Latency p95", "healthmon:latency_p95_seconds:5m", 0, 5, 12, 8, unit="s"),
    panel(
        "timeseries", "Error ratio (5m)", "healthmon:error_ratio:5m", 12, 5, 12, 8, unit="percentunit",
        extra={"defaults": {"min": 0, "max": 1}},
    ),
    panel("timeseries", "Error budget burn rate (1h)", "healthmon:burn_rate:1h", 0, 13, 12, 8, legend="{{service}}"),
    panel(
        "timeseries", "Check rate", 'sum by (service, result) (rate(healthmon_checks_total[5m]))', 12, 13, 12, 8,
        unit="ops", legend="{{service}} {{result}}",
    ),
    panel(
        "stat", "Open incidents", "sum(healthmon_open_incidents)", 0, 21, 6, 4, legend="open",
        extra={"defaults": thresholds(("green", None), ("red", 1)), "options": {"colorMode": "background"}},
    ),
    panel(
        "stat", "Incidents opened (24h)", "sum(increase(healthmon_incidents_total[24h]))", 6, 21, 6, 4, legend="24h",
        extra={"defaults": {"decimals": 0}},
    ),
]

dashboard = {
    "uid": "healthmon-slo",
    "title": "Service Health & SLOs",
    "tags": ["healthmon"],
    "timezone": "browser",
    "schemaVersion": 39,
    "version": 1,
    "refresh": "15s",
    "time": {"from": "now-1h", "to": "now"},
    "templating": {"list": []},
    "panels": panels,
}

out = Path(sys.argv[1] if len(sys.argv) > 1 else "monitoring/grafana/dashboards/slo-overview.json")
out.write_text(json.dumps(dashboard, indent=2) + "\n")
print(f"wrote {out}")
