import json
import logging
from pathlib import Path

from sqlalchemy import func, select

from app.db import session_scope
from app.models import Service
from app.schemas import ServiceCreate

log = logging.getLogger("healthmon.seed")


def seed_demo(base_url: str) -> None:
    with session_scope() as db:
        if db.scalar(select(func.count(Service.id))):
            return
        db.add_all(
            [
                Service(name="Demo API", url=f"{base_url}/ok", interval_seconds=10, slo_target=99.9),
                Service(name="Demo Checkout (flaky)", url=f"{base_url}/flaky", interval_seconds=10, slo_target=99.0),
                Service(name="Demo Switch", url=f"{base_url}/down", interval_seconds=10, slo_target=99.5),
                Service(name="Demo Reports (slow)", url=f"{base_url}/slow", interval_seconds=15, slo_target=99.0),
            ]
        )


def seed_from_file(path: str) -> int:
    file = Path(path)
    if not file.is_file():
        log.warning("services file not found: %s", path)
        return 0
    created = 0
    with session_scope() as db:
        existing = set(db.scalars(select(Service.name)))
        for item in json.loads(file.read_text(encoding="utf-8")):
            if item["name"] in existing:
                continue
            db.add(Service(**ServiceCreate(**item).model_dump(mode="json")))
            existing.add(item["name"])
            created += 1
    log.info("registered %d services from %s", created, path)
    return created
