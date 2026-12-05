from sqlalchemy import func, select

from app.db import session_scope
from app.models import Service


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
