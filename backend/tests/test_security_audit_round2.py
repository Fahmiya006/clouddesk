"""Security audit, round 2 (copied from the security audit thread).

Each test asserts the SECURE behaviour. A FAILING test means the weakness is real.
"""

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.export import csv_response
from app.modules.audit.models import AuditLog
from app.modules.monitors.models import Monitor
from tests.conftest import register_and_login
from tests.test_orgs import add_member


@pytest.fixture
def db(alice):
    with SessionLocal() as session:
        yield session


def _monitor(client, org_id, **extra):
    body = {"name": "API", "url": "https://api.example.com", **extra}
    r = client.post(f"/api/v1/orgs/{org_id}/monitors", json=body)
    assert r.status_code == 201, r.text
    return r.json()["id"]


# ---------- R2-1: masked header round-trip destroys the secret ----------


def test_patch_with_masked_value_keeps_real_secret(alice, db):
    client, org_id = alice
    mid = _monitor(client, org_id, request_headers={"Authorization": "Bearer REAL-TOKEN"})
    shown = client.get(f"/api/v1/orgs/{org_id}/monitors/{mid}").json()["request_headers"]
    shown["X-New"] = "1"  # what a dashboard edit form would send back
    r = client.patch(f"/api/v1/orgs/{org_id}/monitors/{mid}", json={"request_headers": shown})
    assert r.status_code == 200, r.text
    db.expire_all()
    assert db.get(Monitor, mid).request_headers["Authorization"] == "Bearer REAL-TOKEN"


# ---------- R2-2: audit log gaps ----------


def _actions(db, org_id):
    db.expire_all()
    return {a.action for a in db.scalars(select(AuditLog).where(AuditLog.org_id == org_id))}


def test_changing_monitor_secret_headers_is_audited(alice, db):
    client, org_id = alice
    mid = _monitor(client, org_id)
    client.patch(
        f"/api/v1/orgs/{org_id}/monitors/{mid}",
        json={"url": "https://other.example.com", "request_headers": {"X-Key": "s"}},
    )
    client.post(f"/api/v1/orgs/{org_id}/monitors/{mid}/pause")
    acts = _actions(db, org_id)
    assert any(a.startswith("monitor.updated") for a in acts), acts
    assert any("pause" in a for a in acts), acts


def test_server_rename_is_audited(alice, db):
    client, org_id = alice
    sid = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "a"}).json()["server"]["id"]
    client.patch(f"/api/v1/orgs/{org_id}/servers/{sid}", json={"name": "b"})
    assert "server.updated" in _actions(db, org_id)


def test_audit_entries_record_ip_address():
    assert "ip_address" in AuditLog.__table__.columns, list(AuditLog.__table__.columns.keys())


def test_admins_can_read_audit_log_and_viewers_cannot(make_client, alice):
    client, org_id = alice
    dave = make_client()
    register_and_login(dave, "dave@example.com", "Dave")
    add_member(client, org_id, "dave@example.com", "viewer")
    assert client.get(f"/api/v1/orgs/{org_id}/audit-logs").status_code == 200
    assert dave.get(f"/api/v1/orgs/{org_id}/audit-logs").status_code == 403


# (R2-3, client IP behind the tunnel, is tested with the deployment config.)


# ---------- Controls that should hold (evidence) ----------


def test_csv_export_neutralises_formulas():
    r = csv_response([{"m": '=HYPERLINK("http://evil")'}, {"m": "+1"}], ["m"], "x.csv")
    body = r.body.decode()
    assert "'=HYPERLINK" in body and "'+1" in body


def test_logs_and_reports_are_org_isolated(alice, bob):
    a, a_org = alice
    b, b_org = bob
    for path in (
        "logs",
        "overview",
        "reports/uptime",
        "reports/infrastructure",
        "reports/incidents",
    ):
        assert b.get(f"/api/v1/orgs/{a_org}/{path}").status_code == 404, path
    assert b.get(f"/api/v1/orgs/{a_org}/alerts").status_code == 404
    assert b.get(f"/api/v1/orgs/{a_org}/alert-rules").status_code == 404
    assert b.get(f"/api/v1/orgs/{a_org}/incidents").status_code == 404


def test_alert_rule_cannot_target_another_orgs_server(alice, bob):
    a, a_org = alice
    b, b_org = bob
    sid = a.post(f"/api/v1/orgs/{a_org}/servers", json={"name": "s"}).json()["server"]["id"]
    r = b.post(
        f"/api/v1/orgs/{b_org}/alert-rules",
        json={"name": "x", "target_type": "server", "server_id": sid, "metric": "server_offline"},
    )
    assert r.status_code == 404


def test_viewer_cannot_change_alerts_or_incidents(make_client, alice):
    client, org_id = alice
    dave = make_client()
    register_and_login(dave, "dave@example.com", "Dave")
    add_member(client, org_id, "dave@example.com", "viewer")
    sid = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "s"}).json()["server"]["id"]
    r = dave.post(
        f"/api/v1/orgs/{org_id}/alert-rules",
        json={"name": "x", "target_type": "server", "server_id": sid, "metric": "server_offline"},
    )
    assert r.status_code == 403


def test_report_with_timezone_less_date_is_a_clean_error(alice):
    client, org_id = alice
    r = client.get(f"/api/v1/orgs/{org_id}/reports/uptime", params={"from": "2026-12-01T00:00:00"})
    assert r.status_code in (200, 422), r.status_code


def test_alert_rule_name_with_newline_is_rejected(alice):
    """Rule names go into email Subject headers; a line break there makes every email for
    the rule fail to send."""
    client, org_id = alice
    sid = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "s"}).json()["server"]["id"]
    r = client.post(
        f"/api/v1/orgs/{org_id}/alert-rules",
        json={
            "name": "CPU\r\nBcc: someone@example.com",
            "target_type": "server",
            "server_id": sid,
            "metric": "cpu_percent",
            "threshold": 90,
        },
    )
    assert r.status_code == 422, r.text


def test_newline_in_subject_cannot_inject_headers():
    from email.message import EmailMessage

    m = EmailMessage()
    with pytest.raises(ValueError):
        m["Subject"] = "[CloudDesk] CPU\r\nBcc: someone@example.com"


def test_audit_log_records_ip_and_auth_events(alice, db):
    client, org_id = alice

    entries = client.get(f"/api/v1/orgs/{org_id}/audit-logs").json()["items"]
    assert entries[0]["ip_address"] == "testclient"

    db.expire_all()
    account_events = {
        a.action for a in db.scalars(select(AuditLog).where(AuditLog.org_id.is_(None)))
    }
    assert "auth.login" in account_events
