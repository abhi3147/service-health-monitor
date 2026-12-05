from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import CheckResult, Incident, Service, utcnow


def evaluate(
    db: Session, service: Service, failure_threshold: int, recovery_threshold: int
) -> tuple[Incident | None, str | None]:
    window = max(failure_threshold, recovery_threshold)
    recent = list(
        db.scalars(
            select(CheckResult)
            .where(CheckResult.service_id == service.id)
            .order_by(CheckResult.id.desc())
            .limit(window)
        )
    )
    if not recent:
        return None, None
    open_incident = db.scalar(select(Incident).where(Incident.service_id == service.id, Incident.status == "open"))
    latest = recent[0]

    if open_incident is None:
        head = recent[:failure_threshold]
        if len(head) == failure_threshold and all(not r.success for r in head):
            incident = Incident(
                service_id=service.id,
                status="open",
                started_at=head[-1].checked_at,
                failure_count=failure_threshold,
                last_error=latest.error,
            )
            db.add(incident)
            db.flush()
            return incident, "opened"
        return None, None

    if not latest.success:
        open_incident.failure_count += 1
        open_incident.last_error = latest.error
    head = recent[:recovery_threshold]
    if len(head) == recovery_threshold and all(r.success for r in head):
        open_incident.status = "resolved"
        open_incident.resolved_at = utcnow()
        db.flush()
        return open_incident, "resolved"
    return None, None
