from datetime import timedelta

from app.core.incidents import evaluate
from app.models import CheckResult, Service, utcnow


def _service(db):
    service = Service(name="svc", url="http://x.test")
    db.add(service)
    db.flush()
    return service


def _check(db, service, success, offset=0):
    row = CheckResult(
        service_id=service.id,
        success=success,
        status_code=200 if success else 500,
        error=None if success else "boom",
        checked_at=utcnow() + timedelta(seconds=offset),
    )
    db.add(row)
    db.flush()


def test_opens_after_threshold_and_resolves_after_recovery(db):
    service = _service(db)
    for i in range(2):
        _check(db, service, False, i)
        assert evaluate(db, service, 3, 2) == (None, None)
    _check(db, service, False, 2)
    incident, event = evaluate(db, service, 3, 2)
    assert event == "opened" and incident.status == "open" and incident.failure_count == 3

    _check(db, service, False, 3)
    assert evaluate(db, service, 3, 2) == (None, None)
    assert incident.failure_count == 4

    _check(db, service, True, 4)
    assert evaluate(db, service, 3, 2) == (None, None)
    _check(db, service, True, 5)
    resolved, event = evaluate(db, service, 3, 2)
    assert event == "resolved" and resolved.status == "resolved" and resolved.resolved_at is not None


def test_intermittent_failure_does_not_open(db):
    service = _service(db)
    for i, ok in enumerate([False, False, True, False, False]):
        _check(db, service, ok, i)
        assert evaluate(db, service, 3, 2)[1] is None


def test_no_duplicate_incident_while_open(db):
    service = _service(db)
    for i in range(3):
        _check(db, service, False, i)
    assert evaluate(db, service, 3, 2)[1] == "opened"
    _check(db, service, False, 3)
    assert evaluate(db, service, 3, 2) == (None, None)
