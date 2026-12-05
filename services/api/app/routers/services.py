from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.checker import run_check
from app.db import get_db
from app.models import CheckResult, Service
from app.schemas import CheckOut, ServiceCreate, ServiceOut, ServiceUpdate

router = APIRouter(prefix="/api/services", tags=["services"])


def _get(db: Session, service_id: int) -> Service:
    service = db.get(Service, service_id)
    if service is None:
        raise HTTPException(404, "service not found")
    return service


@router.post("", response_model=ServiceOut, status_code=201)
def create_service(body: ServiceCreate, db: Session = Depends(get_db)):
    data = body.model_dump()
    data["url"] = str(body.url)
    service = Service(**data)
    db.add(service)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "a service with this name already exists") from None
    return service


@router.get("", response_model=list[ServiceOut])
def list_services(db: Session = Depends(get_db)):
    return list(db.scalars(select(Service).order_by(Service.id)))


@router.get("/{service_id}", response_model=ServiceOut)
def get_service(service_id: int, db: Session = Depends(get_db)):
    return _get(db, service_id)


@router.patch("/{service_id}", response_model=ServiceOut)
def update_service(service_id: int, body: ServiceUpdate, db: Session = Depends(get_db)):
    service = _get(db, service_id)
    for key, value in body.model_dump(exclude_unset=True).items():
        setattr(service, key, str(value) if key == "url" else value)
    try:
        db.flush()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "a service with this name already exists") from None
    return service


@router.delete("/{service_id}", status_code=204)
def delete_service(service_id: int, db: Session = Depends(get_db)):
    db.delete(_get(db, service_id))


@router.post("/{service_id}/check", response_model=CheckOut)
async def check_now(service_id: int, db: Session = Depends(get_db)):
    _get(db, service_id)
    check_id = await run_check(service_id, get_settings())
    db.expire_all()
    return db.get(CheckResult, check_id)


@router.get("/{service_id}/checks", response_model=list[CheckOut])
def list_checks(service_id: int, limit: int = Query(50, ge=1, le=1000), db: Session = Depends(get_db)):
    _get(db, service_id)
    return list(
        db.scalars(
            select(CheckResult).where(CheckResult.service_id == service_id).order_by(CheckResult.id.desc()).limit(limit)
        )
    )
