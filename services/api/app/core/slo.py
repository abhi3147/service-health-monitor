from datetime import timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models import CheckResult, Service, utcnow


def window_stats(db: Session, service_id: int, since) -> tuple[int, int, float | None]:
    row = db.execute(
        select(
            func.count(CheckResult.id),
            func.coalesce(func.sum(case((CheckResult.success.is_(True), 1), else_=0)), 0),
            func.avg(CheckResult.latency_ms),
        ).where(CheckResult.service_id == service_id, CheckResult.checked_at >= since)
    ).one()
    return int(row[0]), int(row[1]), (float(row[2]) if row[2] is not None else None)


def compute_slo(db: Session, service: Service, window_days: int) -> dict:
    since = utcnow() - timedelta(days=window_days)
    total, ok, avg_latency = window_stats(db, service.id, since)
    failed = total - ok
    target = service.slo_target / 100.0
    allowed_error = 1.0 - target
    availability = ok / total if total else 1.0
    budget_total = allowed_error * total
    if budget_total > 0:
        remaining = 1.0 - failed / budget_total
    else:
        remaining = 1.0 if failed == 0 else 0.0
    if total and allowed_error > 0:
        burn_rate = (failed / total) / allowed_error
    else:
        burn_rate = 0.0 if failed == 0 else float("inf")
    return {
        "service_id": service.id,
        "service": service.name,
        "window_days": window_days,
        "target": service.slo_target,
        "total_checks": total,
        "failed_checks": failed,
        "availability": availability,
        "error_budget_total": budget_total,
        "error_budget_consumed": float(failed),
        "error_budget_remaining": remaining,
        "burn_rate": burn_rate if burn_rate != float("inf") else 9999.0,
        "avg_latency_ms": avg_latency,
    }


def daily_uptime(db: Session, service_id: int, days: int) -> dict[str, float]:
    since = utcnow() - timedelta(days=days - 1)
    since = since.replace(hour=0, minute=0, second=0, microsecond=0)
    day = func.date(CheckResult.checked_at)
    rows = db.execute(
        select(
            day,
            func.count(CheckResult.id),
            func.coalesce(func.sum(case((CheckResult.success.is_(True), 1), else_=0)), 0),
        )
        .where(CheckResult.service_id == service_id, CheckResult.checked_at >= since)
        .group_by(day)
    ).all()
    return {str(r[0]): (int(r[2]) / int(r[1]) if r[1] else 1.0) for r in rows}
