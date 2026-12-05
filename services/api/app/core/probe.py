import logging
import time
from dataclasses import dataclass

import httpx

from app.config import Settings
from app.core import lambda_probe
from app.models import Service

log = logging.getLogger("healthmon.probe")


@dataclass
class ProbeResult:
    status_code: int | None
    latency_ms: float | None
    success: bool
    error: str | None
    probe: str


def _finish(service: Service, status: int | None, latency: float | None, error: str | None, probe: str) -> ProbeResult:
    ok = error is None and status == service.expected_status
    if not ok and error is None:
        error = f"unexpected status {status}, expected {service.expected_status}"
    return ProbeResult(status, latency, ok, error, probe)


async def probe_local(service: Service) -> ProbeResult:
    start = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=service.timeout_seconds, follow_redirects=True) as client:
            response = await client.request(service.method, service.url, headers={"User-Agent": "healthmon-probe/1.0"})
        latency = (time.perf_counter() - start) * 1000
        return _finish(service, response.status_code, latency, None, "local")
    except Exception as exc:
        latency = (time.perf_counter() - start) * 1000
        return _finish(service, None, latency, f"{type(exc).__name__}: {exc}", "local")


async def run_probe(service: Service, settings: Settings) -> ProbeResult:
    if settings.probe_mode == "local":
        return await probe_local(service)
    if lambda_probe.is_ready():
        try:
            data = await lambda_probe.probe_lambda(service, settings)
            return _finish(service, data.get("status_code"), data.get("latency_ms"), data.get("error"), "lambda")
        except Exception as exc:
            log.warning("lambda probe failed: %s", exc)
            lambda_probe.mark_unavailable(settings)
            if settings.probe_mode == "lambda":
                return _finish(service, None, None, f"lambda probe failed: {exc}", "lambda")
    elif settings.probe_mode == "lambda":
        return _finish(service, None, None, "lambda probe not ready", "lambda")
    return await probe_local(service)
