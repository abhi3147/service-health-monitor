from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.slo import compute_slo
from app.db import get_db
from app.models import Service
from app.schemas import SLOOut

router = APIRouter(prefix="/api/slo", tags=["slo"])


@router.get("", response_model=list[SLOOut])
def all_slos(window_days: int | None = Query(None, ge=1, le=365), db: Session = Depends(get_db)):
    days = window_days or get_settings().slo_window_days
    return [compute_slo(db, s, days) for s in db.scalars(select(Service).order_by(Service.id))]


@router.get("/{service_id}", response_model=SLOOut)
def service_slo(service_id: int, window_days: int | None = Query(None, ge=1, le=365), db: Session = Depends(get_db)):
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(404, "service not found")
    return compute_slo(db, service, window_days or get_settings().slo_window_days)
