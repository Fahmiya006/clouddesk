"""Reports, metric trends, CSV export, activity logs and secret scrubbing."""

import logging
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.logging import RedactingFilter
from app.core.models import utcnow
from app.core.redaction import redact, redact_text
from app.modules.alerts.models import Alert
from app.modules.analytics import cleanup
from app.modules.incidents.models import Incident
from app.modules.logs import service as logs
from app.modules.logs.models import LogRecord
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.servers.models import MetricPoint, Server


@pytest.fixture
def db(alice):
    with SessionLocal() as session:
        yield session


def make_server(alice, name="web-1", tags=None):
    client, org_id = alice
    body = client.post(
        f"/api/v1/orgs/{org_id}/servers", json={"name": name, "tags": tags or []}
    ).json()
    return body["server"]["id"]


def add_points(db, server_id, values, minutes_ago_start=50):
    server = db.get(Server, server_id)
    for i, cpu in enumerate(values):
        db.add(
            MetricPoint(
                server_id=server.id,
                org_id=server.org_id,
                recorded_at=utcnow() - timedelta(minutes=minutes_ago_start - i),
                cpu_percent=cpu,
                memory_percent=50.0,
                disk_percent=70.0,
                net_in_bytes_per_sec=1000,
                net_out_bytes_per_sec=2000,
            )
        )
    db.commit()


# --- Server metric trends ------------------------------------------------------------


def test_server_metric_series_is_bucketed(alice, db):
    client, org_id = alice
    sid = make_server(alice)
    add_points(db, sid, [10, 20, 30, 40])

    body = client.get(
        f"/api/v1/orgs/{org_id}/servers/{sid}/metrics",
        params={"range": "1h", "metrics": "cpu_percent,net_in_bytes_per_sec"},
    ).json()

    assert body["bucket_seconds"] == 60
    assert [p["v"] for p in body["series"]["cpu_percent"]] == [10, 20, 30, 40]
    assert body["series"]["net_in_bytes_per_sec"][0]["v"] == 1000


def test_metric_series_rejects_unknown_metric_and_bad_period(alice):
    client, org_id = alice
    sid = make_server(alice)
    url = f"/api/v1/orgs/{org_id}/servers/{sid}/metrics"

    assert client.get(url, params={"metrics": "password"}).status_code == 422
    now = utcnow()
    bad = {"from": now.isoformat(), "to": (now - timedelta(hours=1)).isoformat()}
    assert client.get(url, params=bad).status_code == 422
    too_long = {"from": (now - timedelta(days=200)).isoformat()}
    assert client.get(url, params=too_long).status_code == 422


# --- Reports -------------------------------------------------------------------------------


def test_infrastructure_report_with_server_and_tag_filters(alice, db):
    client, org_id = alice
    web = make_server(alice, "web-1", ["production"])
    dbs = make_server(alice, "db-1", ["database"])
    add_points(db, web, [10, 20, 30, 100])
    add_points(db, dbs, [5])

    report = client.get(f"/api/v1/orgs/{org_id}/reports/infrastructure").json()
    by_name = {row["server_name"]: row for row in report["items"]}
    assert by_name["web-1"]["cpu_percent_avg"] == 40
    assert by_name["web-1"]["cpu_percent_max"] == 100
    assert by_name["web-1"]["samples"] == 4
    assert by_name["db-1"]["samples"] == 1

    tagged = client.get(
        f"/api/v1/orgs/{org_id}/reports/infrastructure", params={"tag": "database"}
    ).json()
    assert [r["server_name"] for r in tagged["items"]] == ["db-1"]
    one = client.get(
        f"/api/v1/orgs/{org_id}/reports/infrastructure", params={"server_id": web}
    ).json()
    assert [r["server_name"] for r in one["items"]] == ["web-1"]


def test_report_respects_date_filter(alice, db):
    client, org_id = alice
    sid = make_server(alice)
    add_points(db, sid, [90], minutes_ago_start=60 * 48)  # two days ago
    add_points(db, sid, [10])

    last_day = client.get(f"/api/v1/orgs/{org_id}/reports/infrastructure").json()
    week = client.get(
        f"/api/v1/orgs/{org_id}/reports/infrastructure",
        params={"from": (utcnow() - timedelta(days=7)).isoformat()},
    ).json()

    assert last_day["items"][0]["cpu_percent_max"] == 10
    assert week["items"][0]["cpu_percent_max"] == 90


def test_report_is_paginated(alice):
    client, org_id = alice
    for i in range(3):
        make_server(alice, f"s{i}")
    url = f"/api/v1/orgs/{org_id}/reports/infrastructure"

    first = client.get(url, params={"limit": 2}).json()
    second = client.get(url, params={"limit": 2, "cursor": first["next_cursor"]}).json()

    assert len(first["items"]) == 2 and first["has_more"]
    assert len(second["items"]) == 1 and not second["has_more"]


def test_uptime_report(alice, db):
    client, org_id = alice
    mid = client.post(
        f"/api/v1/orgs/{org_id}/monitors", json={"name": "Shop", "url": "https://example.com"}
    ).json()["id"]
    for i, up in enumerate([True, True, True, False]):
        db.add(
            CheckResult(
                monitor_id=mid,
                checked_at=utcnow() - timedelta(minutes=i + 1),
                is_up=up,
                status_code=200 if up else 500,
                response_time_ms=100 * (i + 1),
            )
        )
    db.commit()

    row = client.get(f"/api/v1/orgs/{org_id}/reports/uptime").json()["items"][0]

    assert row["checks"] == 4
    assert row["failures"] == 1
    assert row["uptime_percent"] == 75.0
    assert row["avg_response_ms"] == 250.0
    assert row["max_response_ms"] == 400


def test_incident_report_counts_and_mean_times(alice, db):
    client, org_id = alice
    sid = make_server(alice)
    now = utcnow()
    db.add_all(
        [
            Incident(
                org_id=org_id,
                number=1,
                title="a",
                status="resolved",
                severity="critical",
                server_id=sid,
                created_at=now - timedelta(hours=2),
                acknowledged_at=now - timedelta(hours=2) + timedelta(minutes=10),
                resolved_at=now - timedelta(hours=1),
            ),
            Incident(
                org_id=org_id,
                number=2,
                title="b",
                status="open",
                severity="warning",
                server_id=sid,
                created_at=now - timedelta(minutes=30),
            ),
        ]
    )
    db.commit()

    report = client.get(f"/api/v1/orgs/{org_id}/reports/incidents").json()

    assert report["total"] == 2
    assert report["by_status"] == {"open": 1, "acknowledged": 0, "resolved": 1}
    assert report["by_severity"]["critical"] == 1
    assert report["mean_time_to_acknowledge_seconds"] == 600
    assert report["mean_time_to_resolve_seconds"] == 3600
    assert report["top_targets"] == [{"name": "web-1", "incidents": 2}]


def test_reports_export_as_csv(alice, db):
    client, org_id = alice
    sid = make_server(alice, "=cmd|' /C calc'!A0")  # a "CSV injection" attempt
    add_points(db, sid, [10])

    response = client.get(f"/api/v1/orgs/{org_id}/reports/infrastructure", params={"format": "csv"})

    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/csv")
    assert "attachment" in response.headers["content-disposition"]
    lines = response.text.splitlines()
    assert lines[0].startswith("server_id,server_name")
    assert "'=cmd" in lines[1]  # neutralised: spreadsheets won't run it
    for kind in ("uptime", "incidents"):
        csv = client.get(f"/api/v1/orgs/{org_id}/reports/{kind}", params={"format": "csv"})
        assert csv.status_code == 200


def test_reports_are_isolated_between_orgs(alice, bob, db):
    _, alice_org = alice
    bob_client, bob_org = bob
    sid = make_server(alice)
    add_points(db, sid, [99])

    assert bob_client.get(f"/api/v1/orgs/{alice_org}/reports/infrastructure").status_code == 404
    assert bob_client.get(f"/api/v1/orgs/{bob_org}/servers/{sid}/metrics").status_code == 404
    bob_report = bob_client.get(f"/api/v1/orgs/{bob_org}/reports/infrastructure").json()
    assert bob_report["items"] == []
    filtered = bob_client.get(
        f"/api/v1/orgs/{bob_org}/reports/infrastructure", params={"server_id": sid}
    ).json()
    assert filtered["items"] == []


def test_overview_counts(alice, db):
    client, org_id = alice
    make_server(alice)
    client.post(f"/api/v1/orgs/{org_id}/monitors", json={"name": "A", "url": "https://a.example"})

    body = client.get(f"/api/v1/orgs/{org_id}/overview").json()

    assert body["servers"]["pending"] == 1
    assert body["monitors"]["pending"] == 1
    assert body["open_incidents"] == 0
    assert body["uptime_24h_percent"] is None


# --- Activity logs ---------------------------------------------------------------------------


def test_events_write_structured_logs_and_search_works(alice, db):
    client, org_id = alice
    sid = make_server(alice)
    server = db.get(Server, sid)
    logs.write(db, server.org_id, "info", "agent", "Server web-1: first report", server_id=sid)
    logs.write(db, server.org_id, "error", "uptime", "Shop is DOWN", status_code=503)
    logs.write(db, server.org_id, "warning", "uptime", "Check failed for Shop: timeout")
    db.commit()
    url = f"/api/v1/orgs/{org_id}/logs"

    everything = client.get(url).json()["items"]
    assert [r["message"] for r in everything][0] == "Check failed for Shop: timeout"  # newest
    assert all(r["created_at"] for r in everything)

    warnings_up = client.get(url, params={"level": "warning"}).json()["items"]
    assert {r["level"] for r in warnings_up} == {"warning", "error"}

    search = client.get(url, params={"q": "down"}).json()["items"]
    assert [r["message"] for r in search] == ["Shop is DOWN"]
    assert search[0]["context"] == {"status_code": 503}

    by_source = client.get(url, params={"source": "agent", "server_id": sid}).json()["items"]
    assert len(by_source) == 1

    literal = client.get(url, params={"q": "%"}).json()["items"]
    assert literal == []  # % is searched literally, not as a wildcard


def test_logs_are_paginated_exportable_and_isolated(alice, bob, db):
    client, org_id = alice
    bob_client, bob_org = bob
    for i in range(3):
        logs.write(db, org_id, "info", "system", f"event {i}")
    db.commit()
    url = f"/api/v1/orgs/{org_id}/logs"

    first = client.get(url, params={"limit": 2}).json()
    second = client.get(url, params={"limit": 2, "cursor": first["next_cursor"]}).json()
    assert len(first["items"]) == 2 and len(second["items"]) == 1

    csv = client.get(url, params={"format": "csv"})
    assert csv.text.splitlines()[0] == "id,created_at,level,source,message,server_id,monitor_id"
    assert len(csv.text.splitlines()) == 4

    assert bob_client.get(url).status_code == 404
    assert bob_client.get(f"/api/v1/orgs/{bob_org}/logs").json()["items"] == []


def test_real_events_are_logged(alice, db):
    """Opening an incident (via the alert evaluator) leaves activity log entries."""
    from app.modules.alerts import evaluator
    from app.modules.alerts.models import AlertRule

    client, org_id = alice
    mid = client.post(
        f"/api/v1/orgs/{org_id}/monitors", json={"name": "Shop", "url": "https://example.com"}
    ).json()["id"]
    monitor = db.get(Monitor, mid)
    monitor.current_status = "down"
    db.commit()
    evaluator.evaluate_rules(db, lambda *a: None, monitor_id=monitor.id)

    messages = [r.message for r in db.scalars(select(LogRecord).order_by(LogRecord.id))]
    assert any(m.startswith("Alert FIRING: Shop is down") for m in messages)
    assert any(m.startswith("Incident INC-1 opened") for m in messages)
    assert db.scalar(select(AlertRule)) is not None and db.scalar(select(Alert)) is not None


# --- Secret scrubbing ----------------------------------------------------------------------


@pytest.mark.parametrize(
    "text, secret",
    [
        ("agent key cd_agent_abcdefghijklmnop failed", "abcdefghijklmnop"),
        ("Authorization: Bearer abc.def.ghi", "abc.def.ghi"),
        ("token eyJhbGciOi.eyJzdWIiOiIx.c2lnbmF0dXJl here", "eyJhbGciOi"),
        ("GET /x?password=hunter2&a=1", "hunter2"),
        ("postgresql+psycopg://clouddesk:s3cret@db:5432/x", "s3cret"),
    ],
)
def test_secrets_are_scrubbed_from_text(text, secret):
    assert secret not in redact_text(text)


def test_sensitive_keys_are_scrubbed_from_structured_context():
    data = {"user": "sam", "password": "hunter2", "nested": {"api_key": "k", "ok": 1}}

    assert redact(data) == {
        "user": "sam",
        "password": "****",
        "nested": {"api_key": "****", "ok": 1},
    }


def test_stored_log_records_are_scrubbed(alice, db):
    client, org_id = alice
    logs.write(
        db,
        org_id,
        "error",
        "system",
        "Login failed with Bearer abc123",
        authorization="Bearer abc123",
        detail="key=cd_agent_zzzzzzzzzz",
    )
    db.commit()

    body = client.get(f"/api/v1/orgs/{org_id}/logs").text

    assert "abc123" not in body
    assert "zzzzzzzzzz" not in body


def test_application_log_lines_are_scrubbed():
    record = logging.LogRecord(
        "x", logging.INFO, __file__, 1, "using key %s", ("cd_agent_secret123",), None
    )

    RedactingFilter().filter(record)

    assert "secret123" not in record.getMessage()


# --- Retention -------------------------------------------------------------------------------


def test_cleanup_deletes_only_old_rows(alice, db):
    _, org_id = alice
    sid = make_server(alice)
    add_points(db, sid, [1], minutes_ago_start=60 * 24 * 8)  # 8 days old
    add_points(db, sid, [2])
    old_log = LogRecord(
        org_id=org_id,
        created_at=utcnow() - timedelta(days=31),
        level="info",
        level_no=20,
        source="system",
        message="old",
    )
    db.add(old_log)
    logs.write(db, org_id, "info", "system", "new")
    db.commit()

    result = cleanup.run_cleanup(db)

    assert result["metric_points"] == 1
    assert result["log_records"] == 1
    assert [p.cpu_percent for p in db.scalars(select(MetricPoint))] == [2]
    assert [r.message for r in db.scalars(select(LogRecord))] == ["new"]
