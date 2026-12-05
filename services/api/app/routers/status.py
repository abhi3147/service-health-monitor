from datetime import timedelta

from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.slo import daily_uptime, window_stats
from app.db import get_db
from app.models import CheckResult, Incident, Service, utcnow

router = APIRouter(prefix="/api/status", tags=["status"])

HISTORY_DAYS = 90


def _uptime(db: Session, service_id: int, hours: int) -> float | None:
    total, ok, _ = window_stats(db, service_id, utcnow() - timedelta(hours=hours))
    return round(ok / total * 100, 3) if total else None


def _incident_view(incident: Incident, names: dict[int, str]) -> dict:
    return {
        "id": incident.id,
        "service": names.get(incident.service_id, "unknown"),
        "status": incident.status,
        "started_at": incident.started_at.isoformat() + "Z",
        "resolved_at": incident.resolved_at.isoformat() + "Z" if incident.resolved_at else None,
    }


@router.get("")
def public_status(db: Session = Depends(get_db)):
    services = list(db.scalars(select(Service).where(Service.enabled.is_(True)).order_by(Service.id)))
    names = {s.id: s.name for s in db.scalars(select(Service))}
    open_ids = set(db.scalars(select(Incident.service_id).where(Incident.status == "open")))
    today = utcnow().date()
    items = []
    for service in services:
        last = db.scalar(
            select(CheckResult).where(CheckResult.service_id == service.id).order_by(CheckResult.id.desc()).limit(1)
        )
        if service.id in open_ids:
            state = "outage"
        elif last is None:
            state = "no_data"
        elif not last.success:
            state = "degraded"
        else:
            state = "operational"
        daily = daily_uptime(db, service.id, HISTORY_DAYS)
        history = []
        for offset in range(HISTORY_DAYS - 1, -1, -1):
            day = str(today - timedelta(days=offset))
            value = daily.get(day)
            history.append({"date": day, "uptime": round(value * 100, 3) if value is not None else None})
        items.append(
            {
                "id": service.id,
                "name": service.name,
                "status": state,
                "latency_ms": round(last.latency_ms, 1) if last and last.latency_ms is not None else None,
                "last_checked": last.checked_at.isoformat() + "Z" if last else None,
                "uptime_24h": _uptime(db, service.id, 24),
                "uptime_7d": _uptime(db, service.id, 24 * 7),
                "uptime_30d": _uptime(db, service.id, 24 * 30),
                "slo_target": service.slo_target,
                "history": history,
            }
        )

    states = [i["status"] for i in items]
    if not items:
        overall = "no_data"
    elif all(s == "outage" for s in states):
        overall = "major_outage"
    elif "outage" in states:
        overall = "partial_outage"
    elif "degraded" in states:
        overall = "degraded"
    else:
        overall = "operational"

    active = list(db.scalars(select(Incident).where(Incident.status == "open").order_by(Incident.id.desc())))
    recent = list(
        db.scalars(select(Incident).where(Incident.status == "resolved").order_by(Incident.id.desc()).limit(10))
    )
    return {
        "overall": overall,
        "generated_at": utcnow().isoformat() + "Z",
        "services": items,
        "active_incidents": [_incident_view(i, names) for i in active],
        "recent_incidents": [_incident_view(i, names) for i in recent],
    }
