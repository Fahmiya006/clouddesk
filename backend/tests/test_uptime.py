"""Uptime checker tests. HTTP and DNS are faked, so no real network is used."""

from datetime import timedelta

import httpx
import pytest

from app.core.database import SessionLocal
from app.core.models import utcnow
from app.modules.monitors import checker
from app.modules.monitors.models import CheckResult, Monitor
from app.workers import tasks

PUBLIC_DNS = {"example.com": ["93.184.215.14"], "www.example.com": ["93.184.215.14"]}


def fake_resolver(host: str, port: int) -> list[str]:
    if host == "rebind.example.com":
        return ["127.0.0.1"]  # public name secretly pointing at localhost
    if host not in PUBLIC_DNS:
        raise OSError("not found")
    return PUBLIC_DNS[host]


def client_returning(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler))


def make_monitor(db, org_id, **overrides) -> Monitor:
    data = {
        "org_id": org_id,
        "name": "Homepage",
        "url": "https://example.com/",
        "interval_seconds": 60,
        "timeout_seconds": 5,
        "next_check_at": utcnow(),
    }
    monitor = Monitor(**(data | overrides))
    db.add(monitor)
    db.commit()
    return monitor


@pytest.fixture
def db(alice):
    with SessionLocal() as session:
        yield session


@pytest.fixture
def org_id(alice):
    return alice[1]


def check(db, monitor, handler):
    return checker.run_check(db, monitor.id, client_returning(handler), fake_resolver)


# --- Single checks -------------------------------------------------------------


def test_successful_check_marks_monitor_up(db, org_id):
    monitor = make_monitor(db, org_id)

    result = check(db, monitor, lambda request: httpx.Response(200))

    assert result == ("pending", "up")
    row = db.query(CheckResult).one()
    assert row.is_up is True
    assert row.status_code == 200
    assert row.response_time_ms is not None
    assert monitor.next_check_at > utcnow()


def test_unexpected_status_is_recorded_as_failure(db, org_id):
    monitor = make_monitor(db, org_id)

    check(db, monitor, lambda request: httpx.Response(500))

    row = db.query(CheckResult).one()
    assert row.is_up is False
    assert row.status_code == 500
    assert row.error == "unexpected status 500"


def test_expected_status_codes_are_respected(db, org_id):
    monitor = make_monitor(db, org_id, expected_status_codes=[404])

    check(db, monitor, lambda request: httpx.Response(404))

    assert db.query(CheckResult).one().is_up is True


def test_timeout_is_recorded(db, org_id):
    monitor = make_monitor(db, org_id)

    def handler(request):
        raise httpx.ReadTimeout("too slow", request=request)

    check(db, monitor, handler)

    row = db.query(CheckResult).one()
    assert row.is_up is False
    assert row.error == "timeout"
    assert row.status_code is None


def test_connection_error_is_recorded(db, org_id):
    monitor = make_monitor(db, org_id)

    def handler(request):
        raise httpx.ConnectError("refused", request=request)

    check(db, monitor, handler)

    assert db.query(CheckResult).one().error == "connection failed"


def test_two_failures_in_a_row_mark_monitor_down_and_one_success_recovers(db, org_id):
    monitor = make_monitor(db, org_id)
    fail = lambda request: httpx.Response(503)  # noqa: E731

    assert check(db, monitor, fail) == ("pending", "pending")  # one blip isn't "down"
    assert check(db, monitor, fail) == ("pending", "down")
    assert check(db, monitor, lambda request: httpx.Response(200)) == ("down", "up")
    assert monitor.consecutive_failures == 0


# --- SSRF protection at check time -------------------------------------------------


def test_host_resolving_to_private_ip_is_blocked(db, org_id):
    monitor = make_monitor(db, org_id, url="https://rebind.example.com/")
    calls = []

    check(db, monitor, lambda request: calls.append(request) or httpx.Response(200))

    row = db.query(CheckResult).one()
    assert calls == []  # the request was never sent
    assert row.is_up is False
    assert row.error.startswith("blocked:")


def test_redirect_to_internal_address_is_blocked(db, org_id):
    monitor = make_monitor(db, org_id)

    def handler(request):
        if request.headers["host"] == "example.com":
            return httpx.Response(302, headers={"Location": "http://169.254.169.254/latest/"})
        return httpx.Response(200)

    check(db, monitor, handler)

    assert db.query(CheckResult).one().error.startswith("blocked:")


def test_unknown_host_is_recorded_as_dns_failure(db, org_id):
    monitor = make_monitor(db, org_id, url="https://no-such-host.example.net/")

    check(db, monitor, lambda request: httpx.Response(200))

    assert db.query(CheckResult).one().error == "dns lookup failed"


def test_safe_redirect_is_followed(db, org_id):
    monitor = make_monitor(db, org_id)

    def handler(request):
        if request.headers["host"] == "example.com":
            return httpx.Response(301, headers={"Location": "https://www.example.com/"})
        return httpx.Response(200)

    check(db, monitor, handler)

    assert db.query(CheckResult).one().is_up is True


def test_connection_is_pinned_to_the_checked_ip(db, org_id):
    """DNS rebinding: the name resolves to a public IP when we check it, then to
    127.0.0.1. We must connect to the IP we checked, never look the name up again."""
    monitor = make_monitor(db, org_id)
    answers = iter([["93.184.215.14"], ["127.0.0.1"]])
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200)

    checker.run_check(db, monitor.id, client_returning(handler), lambda host, port: next(answers))

    assert [r.url.host for r in seen] == ["93.184.215.14"]
    assert seen[0].headers["host"] == "example.com"
    assert seen[0].extensions["sni_hostname"] == "example.com"
    assert db.query(CheckResult).one().is_up is True


def test_monitors_of_deleted_orgs_are_not_checked(alice, db, org_id, monkeypatch):
    client, _ = alice
    make_monitor(db, org_id)
    client.delete(f"/api/v1/orgs/{org_id}")
    queued = []
    monkeypatch.setattr(tasks.run_monitor_check, "delay", queued.append)

    assert tasks.dispatch_due_checks() == 0


# --- Scheduling ----------------------------------------------------------------


def test_dispatcher_queues_only_due_active_monitors(db, org_id, monkeypatch):
    due = make_monitor(db, org_id, name="due")
    make_monitor(db, org_id, name="later", next_check_at=utcnow() + timedelta(minutes=5))
    make_monitor(db, org_id, name="paused", is_active=False)
    queued = []
    monkeypatch.setattr(tasks.run_monitor_check, "delay", queued.append)

    assert tasks.dispatch_due_checks() == 1
    assert queued == [str(due.id)]
    # Claimed monitors are pushed forward, so the next run doesn't queue them again.
    assert tasks.dispatch_due_checks() == 0


# --- Uptime statistics via the API ---------------------------------------------------


def add_results(db, monitor, pattern, minutes_ago=10):
    now = utcnow()
    for i, is_up in enumerate(pattern):
        db.add(
            CheckResult(
                monitor_id=monitor.id,
                checked_at=now - timedelta(minutes=minutes_ago + i),
                is_up=is_up,
                status_code=200 if is_up else 500,
                response_time_ms=100 + i,
                error=None if is_up else "unexpected status 500",
            )
        )
    db.commit()


def test_uptime_percentages(alice, db, org_id):
    client, _ = alice
    monitor = make_monitor(db, org_id)
    add_results(db, monitor, [True, True, True, False])  # 75% in the last day
    add_results(db, monitor, [False] * 4, minutes_ago=3 * 24 * 60)  # 4 failures 3 days ago

    body = client.get(f"/api/v1/orgs/{org_id}/monitors/{monitor.id}/uptime").json()

    assert body == {"uptime_24h": 75.0, "uptime_7d": 37.5, "uptime_30d": 37.5}


def test_uptime_is_null_without_checks(alice, db, org_id):
    client, _ = alice
    monitor = make_monitor(db, org_id)

    body = client.get(f"/api/v1/orgs/{org_id}/monitors/{monitor.id}/uptime").json()

    assert body["uptime_24h"] is None


def test_response_time_history_is_bucketed(alice, db, org_id):
    client, _ = alice
    monitor = make_monitor(db, org_id)
    add_results(db, monitor, [True, False, True])

    body = client.get(f"/api/v1/orgs/{org_id}/monitors/{monitor.id}/response-times?range=1h").json()

    assert body["bucket_seconds"] == 60
    assert sum(p["checks"] for p in body["points"]) == 3
    assert sum(p["failures"] for p in body["points"]) == 1


def test_results_history_is_paginated_newest_first(alice, db, org_id):
    client, _ = alice
    monitor = make_monitor(db, org_id)
    add_results(db, monitor, [True, False, True])
    url = f"/api/v1/orgs/{org_id}/monitors/{monitor.id}/results"

    first = client.get(f"{url}?limit=2").json()
    second = client.get(f"{url}?limit=2&cursor={first['next_cursor']}").json()

    assert len(first["items"]) == 2 and first["has_more"] is True
    assert len(second["items"]) == 1 and second["has_more"] is False
    times = [r["checked_at"] for r in first["items"] + second["items"]]
    assert len(set(times)) == 3


def test_history_of_another_orgs_monitor_is_hidden(alice, bob, db, org_id):
    bob_client, bob_org = bob
    monitor = make_monitor(db, org_id)

    for org in (org_id, bob_org):
        base = f"/api/v1/orgs/{org}/monitors/{monitor.id}"
        for path in ("/uptime", "/results", "/response-times"):
            assert bob_client.get(base + path).status_code == 404
