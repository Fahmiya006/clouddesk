"""Alert generation, de-duplication, incidents and notifications."""

from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.models import utcnow
from app.modules.alerts import evaluator
from app.modules.alerts.models import Alert, AlertRule
from app.modules.audit.models import AuditLog
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.monitors.models import Monitor
from app.modules.notifications import email as email_module
from app.modules.notifications import service as notifications
from app.modules.servers.models import MetricPoint, Server


@pytest.fixture
def db(alice):
    with SessionLocal() as session:
        yield session


@pytest.fixture
def sent():
    """Collects (alert_id, event) pairs instead of really queueing emails."""
    return []


@pytest.fixture
def notify(sent):
    return lambda alert_id, event: sent.append((alert_id, event))


@pytest.fixture
def server(alice, db):
    client, org_id = alice
    body = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"}).json()
    return db.get(Server, body["server"]["id"])


@pytest.fixture
def monitor(alice, db):
    client, org_id = alice
    body = client.post(
        f"/api/v1/orgs/{org_id}/monitors", json={"name": "Shop", "url": "https://example.com"}
    ).json()
    return db.get(Monitor, body["id"])


def add_metrics(db, server, minutes_ago=1, **values):
    db.add(
        MetricPoint(
            server_id=server.id,
            org_id=server.org_id,
            recorded_at=utcnow() - timedelta(minutes=minutes_ago),
            **values,
        )
    )
    db.commit()


def make_rule(alice, server, **overrides):
    client, org_id = alice
    body = {
        "name": "CPU high",
        "target_type": "server",
        "server_id": str(server.id),
        "metric": "cpu_percent",
        "operator": "gt",
        "threshold": 90,
        "window_seconds": 300,
        "severity": "critical",
    } | overrides
    response = client.post(f"/api/v1/orgs/{org_id}/alert-rules", json=body)
    assert response.status_code == 201, response.text
    return response.json()


def evaluate(db, rule_id, notify, now=None):
    db.expire_all()  # read the latest data written by the API
    rule = db.get(AlertRule, rule_id)
    return evaluator.evaluate_rule(db, rule, notify, now)


# --- Threshold alerts -------------------------------------------------------------------


@pytest.mark.parametrize("metric", ["cpu_percent", "memory_percent", "disk_percent"])
def test_threshold_breach_fires_alert_and_opens_incident(alice, db, server, notify, sent, metric):
    rule = make_rule(alice, server, metric=metric)
    add_metrics(db, server, **{metric: 95.0})

    assert evaluate(db, rule["id"], notify) == "firing"

    alert = db.scalar(select(Alert))
    assert alert.status == "firing"
    assert alert.severity == "critical"
    assert alert.triggered_value == 95.0
    incident = db.scalar(select(Incident))
    assert incident.status == "open"
    assert incident.number == 1
    assert incident.server_id == server.id
    assert sent == [(alert.id, "firing")]


def test_value_below_threshold_stays_ok(alice, db, server, notify, sent):
    rule = make_rule(alice, server)
    add_metrics(db, server, cpu_percent=40.0)

    assert evaluate(db, rule["id"], notify) == "ok"
    assert db.scalar(select(Alert)) is None
    assert sent == []


def test_continuing_problem_creates_no_duplicates(alice, db, server, notify, sent):
    rule = make_rule(alice, server)
    add_metrics(db, server, cpu_percent=95.0)

    for _ in range(5):  # the evaluator runs every 30 s while CPU stays high
        evaluate(db, rule["id"], notify)

    assert len(db.scalars(select(Alert)).all()) == 1
    assert len(db.scalars(select(Incident)).all()) == 1
    assert len(sent) == 1


def test_recovery_resolves_alert_and_auto_resolves_incident(alice, db, server, notify, sent):
    rule = make_rule(alice, server, window_seconds=60)
    add_metrics(db, server, minutes_ago=0, cpu_percent=95.0)
    evaluate(db, rule["id"], notify)

    later = utcnow() + timedelta(minutes=5)  # the high reading has left the 1-min window
    add_metrics(db, server, minutes_ago=-5, cpu_percent=20.0)
    assert evaluate(db, rule["id"], notify, now=later) == "ok"

    alert = db.scalar(select(Alert))
    assert alert.status == "resolved"
    assert alert.resolved_at is not None
    incident = db.scalar(select(Incident))
    assert incident.status == "resolved"
    assert incident.resolved_by is None  # resolved by the system
    events = [e.type for e in db.scalars(select(IncidentEvent).order_by(IncidentEvent.id))]
    assert events == ["created", "alert_resolved", "resolved"]
    assert [event for _, event in sent] == ["firing", "resolved"]


def test_for_duration_waits_in_pending_before_firing(alice, db, server, notify, sent):
    rule = make_rule(alice, server, for_seconds=300, window_seconds=600)
    add_metrics(db, server, minutes_ago=0, cpu_percent=95.0)
    start = utcnow()

    assert evaluate(db, rule["id"], notify, now=start) == "pending"
    assert evaluate(db, rule["id"], notify, now=start + timedelta(minutes=2)) == "pending"
    assert sent == []
    assert evaluate(db, rule["id"], notify, now=start + timedelta(minutes=5)) == "firing"


def test_non_critical_alert_does_not_open_incident(alice, db, server, notify):
    rule = make_rule(alice, server, severity="warning")
    add_metrics(db, server, cpu_percent=95.0)

    evaluate(db, rule["id"], notify)

    assert db.scalar(select(Alert)).incident_id is None
    assert db.scalar(select(Incident)) is None


def test_two_alerts_on_same_server_share_one_incident(alice, db, server, notify):
    cpu = make_rule(alice, server, metric="cpu_percent")
    memory = make_rule(alice, server, name="Memory high", metric="memory_percent")
    add_metrics(db, server, cpu_percent=95.0, memory_percent=97.0)

    evaluate(db, cpu["id"], notify)
    evaluate(db, memory["id"], notify)

    assert len(db.scalars(select(Alert)).all()) == 2
    incident = db.scalar(select(Incident))
    assert len(db.scalars(select(Incident)).all()) == 1
    types = [e.type for e in db.scalars(select(IncidentEvent).order_by(IncidentEvent.id))]
    assert types == ["created", "alert_fired"]
    assert {a.incident_id for a in db.scalars(select(Alert))} == {incident.id}


def test_muted_rule_records_alert_but_sends_no_email(alice, db, server, notify, sent):
    client, org_id = alice
    rule = make_rule(alice, server)
    until = (utcnow() + timedelta(hours=1)).isoformat()
    client.post(f"/api/v1/orgs/{org_id}/alert-rules/{rule['id']}/mute", json={"until": until})
    add_metrics(db, server, cpu_percent=95.0)

    assert evaluate(db, rule["id"], notify) == "firing"
    assert db.scalar(select(Alert)) is not None
    assert sent == []


# --- Availability alerts (created automatically) ---------------------------------------


def test_new_server_and_monitor_get_default_rules(db, server, monitor):
    rules = {r.metric: r for r in db.scalars(select(AlertRule))}

    assert rules["server_offline"].server_id == server.id
    assert rules["status_down"].monitor_id == monitor.id
    assert all(r.severity == "critical" for r in rules.values())


def test_server_that_stops_reporting_fires_offline_alert(db, server, notify):
    server.last_seen_at = utcnow() - timedelta(minutes=10)
    server.status = "online"
    db.commit()

    assert evaluator.evaluate_rules(db, notify, server_id=server.id) == 1
    assert evaluator.mark_offline_servers(db) == 1

    alert = db.scalar(select(Alert))
    assert "has not reported" in alert.message
    assert db.scalar(select(Incident)).server_id == server.id
    db.refresh(server)
    assert server.status == "offline"


def test_server_that_never_reported_is_not_offline(db, server, notify):
    evaluator.evaluate_rules(db, notify, server_id=server.id)

    assert db.scalar(select(Alert)) is None


def test_application_down_opens_incident_and_recovery_resolves_it(db, monitor, notify, sent):
    monitor.current_status = "down"
    db.commit()
    evaluator.evaluate_rules(db, notify, monitor_id=monitor.id)

    incident = db.scalar(select(Incident))
    assert incident.monitor_id == monitor.id
    assert "Shop is DOWN" in incident.title

    monitor.current_status = "up"
    db.commit()
    evaluator.evaluate_rules(db, notify, monitor_id=monitor.id)

    db.refresh(incident)
    assert incident.status == "resolved"
    assert [event for _, event in sent] == ["firing", "resolved"]


# --- Incident actions via the API -----------------------------------------------------


@pytest.fixture
def open_incident(alice, db, server, notify):
    rule = make_rule(alice, server)
    add_metrics(db, server, cpu_percent=95.0)
    evaluate(db, rule["id"], notify)
    return db.scalar(select(Incident))


def test_acknowledge_and_resolve_incident(alice, open_incident):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/incidents/{open_incident.id}"

    acked = client.post(f"{url}/acknowledge")
    assert acked.status_code == 200
    assert acked.json()["status"] == "acknowledged"
    assert acked.json()["acknowledged_at"] is not None
    assert client.post(f"{url}/acknowledge").status_code == 409  # only open ones

    resolved = client.post(f"{url}/resolve", json={"note": "Restarted the service"})
    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_by"] is not None

    events = client.get(f"{url}/events").json()
    assert [e["type"] for e in events] == ["created", "acknowledged", "resolved"]
    assert events[-1]["body"] == "Restarted the service"

    detail = client.get(url).json()
    assert len(detail["alerts"]) == 1


def test_incident_list_filters_by_status(alice, open_incident):
    client, org_id = alice

    assert len(client.get(f"/api/v1/orgs/{org_id}/incidents?status=open").json()) == 1
    assert client.get(f"/api/v1/orgs/{org_id}/incidents?status=resolved").json() == []
    assert client.get(f"/api/v1/orgs/{org_id}/incidents?status=bogus").status_code == 400


def test_viewer_cannot_acknowledge(alice, make_client, open_incident):
    from tests.conftest import register_and_login

    client, org_id = alice
    viewer = make_client()
    register_and_login(viewer, "viewer@example.com", "Vic")
    client.post(
        f"/api/v1/orgs/{org_id}/members", json={"email": "viewer@example.com", "role": "viewer"}
    )

    url = f"/api/v1/orgs/{org_id}/incidents/{open_incident.id}"
    assert viewer.get(url).status_code == 200
    assert viewer.post(f"{url}/acknowledge").status_code == 403


def test_other_org_cannot_see_incidents_alerts_or_rules(alice, bob, db, open_incident):
    bob_client, bob_org = bob
    _, alice_org = alice
    alert_id = db.scalar(select(Alert)).id
    rule_id = db.scalar(select(Alert)).rule_id

    assert bob_client.get(f"/api/v1/orgs/{alice_org}/incidents").status_code == 404
    for path in (
        f"incidents/{open_incident.id}",
        f"alerts/{alert_id}",
        f"alert-rules/{rule_id}",
    ):
        assert bob_client.get(f"/api/v1/orgs/{bob_org}/{path}").status_code == 404
    assert bob_client.get(f"/api/v1/orgs/{bob_org}/incidents").json() == []


# --- Alert history, rule validation, audit --------------------------------------------


def test_alert_history_newest_first_with_filters(alice, db, server, notify):
    client, org_id = alice
    rule = make_rule(alice, server, window_seconds=60)
    add_metrics(db, server, minutes_ago=0, cpu_percent=95.0)
    evaluate(db, rule["id"], notify)
    later = utcnow() + timedelta(minutes=5)
    evaluate(db, rule["id"], notify, now=later)  # no data in window -> resolves
    add_metrics(db, server, minutes_ago=-5, cpu_percent=99.0)
    evaluate(db, rule["id"], notify, now=later + timedelta(seconds=30))  # fires again

    history = client.get(f"/api/v1/orgs/{org_id}/alerts").json()["items"]
    firing = client.get(f"/api/v1/orgs/{org_id}/alerts?status=firing").json()["items"]

    assert [a["status"] for a in history] == ["firing", "resolved"]
    assert len(firing) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"threshold": None},  # CPU needs a threshold
        {"threshold": 150},  # percentages are 0-100
        {"metric": "status_down"},  # monitor metric on a server rule
        {"severity": "urgent"},
        {"window_seconds": 10},
        {"target_type": "monitor"},  # monitor rule without monitor_id
    ],
)
def test_invalid_rules_are_rejected(alice, server, overrides):
    client, org_id = alice
    body = {
        "name": "CPU high",
        "target_type": "server",
        "server_id": str(server.id),
        "metric": "cpu_percent",
        "threshold": 90,
    } | overrides

    assert client.post(f"/api/v1/orgs/{org_id}/alert-rules", json=body).status_code == 422


def test_rule_cannot_target_another_orgs_server(alice, bob, server):
    bob_client, bob_org = bob
    body = {
        "name": "Spy",
        "target_type": "server",
        "server_id": str(server.id),
        "metric": "cpu_percent",
        "threshold": 1,
    }

    assert bob_client.post(f"/api/v1/orgs/{bob_org}/alert-rules", json=body).status_code == 404


def test_actions_are_recorded_in_audit_log(alice, db, open_incident):
    client, org_id = alice
    client.post(f"/api/v1/orgs/{org_id}/incidents/{open_incident.id}/resolve")

    actions = [
        a.action
        for a in db.scalars(select(AuditLog).order_by(AuditLog.id))
        if not a.action.startswith("auth.")
    ]

    assert actions[:2] == ["server.created", "alert_rule.created"]
    assert "alert.fired" in actions
    assert "incident.opened" in actions
    assert actions[-1] == "incident.resolved"


# --- Email --------------------------------------------------------------------------------


class FakeSMTP:
    sent_messages: list = []

    def __init__(self, host, port, timeout):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def send_message(self, message):
        FakeSMTP.sent_messages.append(message)


def test_alert_email_goes_to_owners_and_admins(alice, db, server, notify, monkeypatch):
    FakeSMTP.sent_messages = []
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    rule = make_rule(alice, server)
    add_metrics(db, server, cpu_percent=95.0)
    evaluate(db, rule["id"], notify)
    alert = db.scalar(select(Alert))

    assert notifications.send_alert_notification(db, alert.id, "firing") is True

    message = FakeSMTP.sent_messages[0]
    assert message["To"] == "alice@example.com"
    assert message["Subject"] == "[CloudDesk] CRITICAL: CPU high"
    assert "95.0" in message.get_content()
