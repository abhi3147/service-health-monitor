# SkyBridge

Real flight-tracking data pipeline monitored by the Service Health Monitor. Data is non-commercial and has no SLA.

```
adsb.lol ─┐ (circuit breaker + failover)         ┌─> /metrics ─> Prometheus ─> Grafana
adsb.fi  ─┴─> collector (Python) ─POST /ingest─> telemetry (C++17) ─┘
METAR / Open-Meteo / FAA delays ─> collector /api/airports
```

## Components

| Path | Role | Port |
|---|---|---|
| `collector/` | FastAPI poller, provider failover, freshness SLO, weather and FAA context | 8100 |
| `gateway/` | Public API gateway: API-key auth, per-client rate limit, aggregated airport summary with graceful degradation | 8300 |
| `telemetry/` | C++17 service: flight-phase classification, arrival/departure events, Prometheus metrics | 8200 |
| `config/` | `airports.json`, `skybridge.json` (services registered in the monitor) | |
| `monitoring/` | Prometheus targets and rules, Grafana dashboard | |

## Run

```
docker compose -f docker-compose.yml -f skybridge/docker-compose.skybridge.yml up -d --build
```

- Collector status: http://localhost:8100/status
- Airports with weather and delays: http://localhost:8100/api/airports
- Telemetry summary: http://localhost:8200/summary
- Dashboard: http://localhost:3000 (SkyBridge Operations)

## Gateway API

```
curl.exe -H "X-API-Key: demo-key" localhost:8300/v1/airports
curl.exe -H "X-API-Key: demo-key" localhost:8300/v1/airports/VOBL/summary
curl.exe -H "X-API-Key: demo-key" "localhost:8300/v1/airports/KJFK/aircraft?limit=5"
curl.exe -H "X-API-Key: demo-key" localhost:8300/v1/airports/KJFK/events
```

`/summary` merges collector context (weather, FAA delays) with telemetry traffic and still answers, with `degraded: true`, when one of the two is down. Set keys with `GATEWAY_API_KEYS=name:key,name2:key2`. OpenAPI docs: http://localhost:8300/docs.

## SLO

Freshness: 99% of polling cycles must return a position newer than 30 s. Burn-rate alerts: `SkyBridgeFreshnessFastBurn`. Other alerts: all providers down, circuit open, failover flapping, telemetry ingest stale, weather stale.

## Failover test

Set `PROVIDERS=adsb.lol,adsb.fi` (default). Block `api.adsb.lol` (for example with an `extra_hosts` entry pointing it to 127.0.0.1) and recreate the collector. After 3 failures the circuit opens, `skybridge_failovers_total` increments and the active provider panel switches to adsb.fi.

## Tests

```
cd skybridge/collector && python -m pytest -q
cd skybridge/gateway && python -m pytest -q
cmake -S skybridge/telemetry -B build -DSKYBRIDGE_USE_SYSTEM_DEPS=ON && cmake --build build && ctest --test-dir build
```
