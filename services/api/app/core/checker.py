import logging

from sqlalchemy import func, select

from app.config import Settings
from app.core import alerts, metrics
from app.core.incidents import evaluate
from app.core.probe import run_probe
from app.core.slo import compute_slo
from app.db import session_scope
from app.models import CheckResult, Incident, Service

log = logging.getLogger("healthmon.checker")


async def run_check(service_id: int, settings: Settings) -> int | None:
    with session_scope() as db:
        service = db.get(Service, service_id)
        if service is None:
            return None

    result = await run_probe(service, settings)

    event = None
    incident_id = None
    with session_scope() as db:
        row = CheckResult(
            service_id=service.id,
            status_code=result.status_code,
            latency_ms=result.latency_ms,
            success=result.success,
            error=result.error,
            probe=result.probe,
        )
        db.add(row)
        db.flush()
        metrics.record_check(service.name, result.success, result.latency_ms)
        incident, event = evaluate(db, service, settings.failure_threshold, settings.recovery_threshold)
        if incident is not None:
            incident_id = incident.id
            if event == "opened":
                metrics.INCIDENTS.labels(service.name).inc()
        open_count = db.scalar(
            select(func.count(Incident.id)).where(Incident.service_id == service.id, Incident.status == "open")
        )
        metrics.set_incident_state(service.name, int(open_count or 0))
        metrics.record_slo(service.name, compute_slo(db, service, settings.slo_window_days))
        check_id = row.id

    if event and incident_id is not None:
        with session_scope() as db:
            incident = db.get(Incident, incident_id)
            await alerts.dispatch(db, event, service, incident, settings.alert_webhook_url)
        log.info("incident %s for %s", event, service.name)
    return check_id
