# Service Health Monitor & Status Page

Registers REST APIs, probes them on a schedule through an AWS Lambda function (LocalStack), stores latency and status codes, opens/resolves incidents with webhook alerts, tracks SLOs and error budgets, and publishes a public status page.

## Run

```bash
docker compose up -d --build
```

| URL | What |
|---|---|
| http://localhost:8080 | Public status page |
| http://localhost:8000/docs | API (Swagger) |
| http://localhost:3000 | Grafana (admin / admin), dashboard "Service Health & SLOs" |
| http://localhost:9090 | Prometheus |
| http://localhost:8001/hook | Webhook sink (received alerts) |

The stack seeds four demo services. Trigger an incident:

```bash
make demo-down      # "Demo Switch" starts returning 503
# after FAILURE_THRESHOLD failed checks an incident opens and a webhook fires
make demo-up        # resolves after RECOVERY_THRESHOLD successful checks
curl localhost:8001/hook
```

## SkyBridge

Real flight-tracking pipeline (Python collector with provider failover, C++ telemetry service) monitored by this project. See [skybridge/README.md](skybridge/README.md).

## Monitored services

`config/services.json` lists real public APIs from other companies (GitHub and Cloudflare status APIs, Wikipedia, Open-Meteo, PokeAPI, JSONPlaceholder, Dog CEO, httpbin). They are registered automatically on API startup (existing names are skipped), checked every 60 seconds, and mounted read-only into the container, so edit the file and run `docker compose restart api` to add more. The four `Demo ...` services stay for injecting failures on demand.

## Register your own service

```bash
curl -X POST localhost:8000/api/services -H 'content-type: application/json' -d '{
  "name": "Payments", "url": "https://example.com/health",
  "interval_seconds": 30, "timeout_seconds": 5, "expected_status": 200, "slo_target": 99.9
}'
```

Set `ALERT_WEBHOOK_URL` (Slack-compatible incoming webhook payload includes a `text` field) and `SEED_DEMO=false` for real use.

## Layout

```
services/api            FastAPI app: scheduler, probes, incidents, alerts, SLO, /metrics
services/lambda_probe   Lambda handler deployed to LocalStack on API startup
services/demo           Flaky target + webhook sink for demos
config/services.json    Real public APIs registered at startup
monitoring/             Prometheus rules, Grafana provisioning + dashboard
statuspage/             Static HTML/CSS/JS served by nginx (proxies /api/status)
scripts/gen_dashboard.py  Regenerates the Grafana dashboard JSON
.github/workflows/ci.yml  lint -> test -> build -> deploy
```

## How it works

- **Scheduler** ticks every second and runs each enabled service when its interval elapses.
- **Probe** runs in Lambda (`PROBE_MODE=auto|lambda|local`). `auto` falls back to a local httpx probe until the Lambda is deployed or if LocalStack is down.
- **Incidents**: open after `FAILURE_THRESHOLD` consecutive failures, resolve after `RECOVERY_THRESHOLD` consecutive successes. Each transition posts a webhook (3 retries) and is logged in `/api/alerts`.
- **SLOs**: availability = successful / total checks over `SLO_WINDOW_DAYS`. Error budget remaining = `1 - failed / ((1 - target) * total)`; burn rate = `error ratio / (1 - target)`. Exposed at `/api/slo` and as Prometheus gauges.
- **Prometheus rules**: 5m/1h error ratio and burn rate recording rules, multi-window fast/slow burn alerts.

## Develop

```bash
cd services/api
pip install -r requirements-dev.txt
python -m pytest -q
PROBE_MODE=local SEED_DEMO=false uvicorn app.main:app --reload
```

## CI/CD (GitHub Actions)

Workflow: `ruff` lint/format, config validation, `promtool` rule check, pytest, JS syntax check, then Docker image builds. On `main` the images are pushed to GitHub Container Registry (`ghcr.io`). The deploy job runs only when you start the workflow manually with `deploy` ticked, on a self-hosted runner that has Docker Compose.

LocalStack is pinned to `3.8` (no auth token needed). Lambda execution needs the Docker socket mounted, as in `docker-compose.yml`.
