import asyncio
import json

import httpx
import pytest

from app.config import get_settings
from app.core import alerts, checker
from app.core.probe import probe_local


def _create(client, **overrides):
    body = {"name": "svc", "url": "http://target.test/health", "interval_seconds": 10}
    body.update(overrides)
    return client.post("/api/services", json=body)


def test_service_crud(client):
    created = _create(client)
    assert created.status_code == 201
    sid = created.json()["id"]
    assert _create(client).status_code == 409
    assert client.get(f"/api/services/{sid}").json()["name"] == "svc"
    patched = client.patch(f"/api/services/{sid}", json={"slo_target": 99.9, "enabled": False})
    assert patched.json()["slo_target"] == 99.9 and patched.json()["enabled"] is False
    assert client.delete(f"/api/services/{sid}").status_code == 204
    assert client.get(f"/api/services/{sid}").status_code == 404


def test_validation(client):
    assert _create(client, url="not-a-url").status_code == 422
    assert _create(client, interval_seconds=1).status_code == 422
    assert _create(client, slo_target=20).status_code == 422


def test_probe_local_success_and_failure(client, monkeypatch):
    def handler(request):
        return httpx.Response(200 if request.url.path == "/ok" else 500)

    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    monkeypatch.setattr("app.core.probe.httpx.AsyncClient", lambda **kw: real(transport=transport, **kw))

    sid = _create(client, url="http://t.test/ok").json()["id"]
    bad = _create(client, name="bad", url="http://t.test/bad").json()["id"]
    from app.db import session_scope
    from app.models import Service

    with session_scope() as db:
        good_result = asyncio.run(probe_local(db.get(Service, sid)))
        bad_result = asyncio.run(probe_local(db.get(Service, bad)))
    assert good_result.success and good_result.status_code == 200
    assert not bad_result.success and "unexpected status 500" in bad_result.error


def test_incident_lifecycle_with_webhook_and_status(client, monkeypatch):
    sent = []

    async def fake_deliver(url, payload, attempts=3):
        sent.append((url, payload))
        return True, 200

    monkeypatch.setattr(alerts, "deliver", fake_deliver)
    monkeypatch.setenv("ALERT_WEBHOOK_URL", "http://hook.test/h")
    monkeypatch.setenv("FAILURE_THRESHOLD", "2")
    monkeypatch.setenv("RECOVERY_THRESHOLD", "1")
    get_settings.cache_clear()
    settings = get_settings()

    up = {"value": False}

    def handler(request):
        return httpx.Response(200 if up["value"] else 503)

    transport = httpx.MockTransport(handler)
    real = httpx.AsyncClient
    monkeypatch.setattr("app.core.probe.httpx.AsyncClient", lambda **kw: real(transport=transport, **kw))

    sid = _create(client).json()["id"]
    for _ in range(2):
        asyncio.run(checker.run_check(sid, settings))
    assert [p["event"] for _, p in sent] == ["incident.opened"]
    assert client.get("/api/status").json()["overall"] == "major_outage"

    up["value"] = True
    asyncio.run(checker.run_check(sid, settings))
    assert [p["event"] for _, p in sent] == ["incident.opened", "incident.resolved"]

    incidents = client.get("/api/incidents").json()
    assert incidents[0]["status"] == "resolved"
    alert_rows = client.get("/api/alerts").json()
    assert len(alert_rows) == 2 and all(a["delivered"] for a in alert_rows)
    assert json.loads(alert_rows[0]["payload"])["service"] == "svc"

    status = client.get("/api/status").json()
    assert status["overall"] == "operational"
    assert status["services"][0]["uptime_24h"] == pytest.approx(33.333, abs=0.01)
    assert len(status["services"][0]["history"]) == 90
    assert "url" not in status["services"][0]

    metrics_text = client.get("/metrics").text
    assert 'healthmon_checks_total{result="failure",service="svc"}' in metrics_text
    assert "healthmon_error_budget_remaining_ratio" in metrics_text


def test_slo_endpoint_and_health(client):
    sid = _create(client).json()["id"]
    assert client.get(f"/api/slo/{sid}").json()["availability"] == 1.0
    assert client.get("/healthz").json()["status"] == "ok"


def test_seed_from_file_is_idempotent(client, tmp_path):
    from app.core.seed import seed_from_file

    file = tmp_path / "services.json"
    file.write_text(
        json.dumps(
            [
                {"name": "Ext A", "url": "https://a.example.com/health", "interval_seconds": 60},
                {"name": "Ext B", "url": "https://b.example.com/health", "slo_target": 99.9},
            ]
        )
    )
    assert seed_from_file(str(file)) == 2
    assert seed_from_file(str(file)) == 0
    names = {s["name"] for s in client.get("/api/services").json()}
    assert {"Ext A", "Ext B"} <= names
    assert seed_from_file(str(tmp_path / "missing.json")) == 0
