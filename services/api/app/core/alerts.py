import asyncio
import json
import logging

import httpx
from sqlalchemy.orm import Session

from app.models import Alert, Incident, Service

log = logging.getLogger("healthmon.alerts")


def build_payload(event: str, service: Service, incident: Incident) -> dict:
    return {
        "event": f"incident.{event}",
        "service": service.name,
        "url": service.url,
        "incident_id": incident.id,
        "status": incident.status,
        "started_at": incident.started_at.isoformat() + "Z",
        "resolved_at": incident.resolved_at.isoformat() + "Z" if incident.resolved_at else None,
        "failure_count": incident.failure_count,
        "last_error": incident.last_error,
        "text": f"[{event.upper()}] {service.name} - {incident.last_error or 'recovered'}",
    }


async def deliver(url: str, payload: dict, attempts: int = 3) -> tuple[bool, int | None]:
    code: int | None = None
    for attempt in range(attempts):
        try:
            async with httpx.AsyncClient(timeout=5) as client:
                response = await client.post(url, json=payload)
            code = response.status_code
            if response.is_success:
                return True, code
        except Exception as exc:
            log.warning("webhook attempt %d failed: %s", attempt + 1, exc)
        await asyncio.sleep(1 + attempt)
    return False, code


async def dispatch(db: Session, event: str, service: Service, incident: Incident, webhook_url: str) -> Alert:
    payload = build_payload(event, service, incident)
    delivered, code = (False, None)
    if webhook_url:
        delivered, code = await deliver(webhook_url, payload)
    alert = Alert(
        incident_id=incident.id,
        event=event,
        payload=json.dumps(payload),
        delivered=delivered,
        response_code=code,
    )
    db.add(alert)
    db.flush()
    return alert
