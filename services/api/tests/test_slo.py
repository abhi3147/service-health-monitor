import pytest

from app.core.slo import compute_slo
from app.models import CheckResult, Service


def _fill(db, service, ok, failed):
    for _ in range(ok):
        db.add(CheckResult(service_id=service.id, success=True, status_code=200, latency_ms=100.0))
    for _ in range(failed):
        db.add(CheckResult(service_id=service.id, success=False, error="x", latency_ms=50.0))
    db.flush()


def test_budget_math(db):
    service = Service(name="a", url="http://a.test", slo_target=99.0)
    db.add(service)
    db.flush()
    _fill(db, service, 990, 5)
    slo = compute_slo(db, service, 30)
    assert slo["total_checks"] == 995
    assert slo["failed_checks"] == 5
    assert slo["availability"] == pytest.approx(990 / 995)
    assert slo["error_budget_total"] == pytest.approx(9.95)
    assert slo["error_budget_remaining"] == pytest.approx(1 - 5 / 9.95)
    assert slo["burn_rate"] == pytest.approx((5 / 995) / 0.01)


def test_budget_exhausted_goes_negative(db):
    service = Service(name="b", url="http://b.test", slo_target=99.0)
    db.add(service)
    db.flush()
    _fill(db, service, 90, 10)
    assert compute_slo(db, service, 30)["error_budget_remaining"] < 0


def test_no_data_is_fully_available(db):
    service = Service(name="c", url="http://c.test")
    db.add(service)
    db.flush()
    slo = compute_slo(db, service, 30)
    assert slo["availability"] == 1.0 and slo["error_budget_remaining"] == 1.0
