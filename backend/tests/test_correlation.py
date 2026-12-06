"""Smart alert correlation: clustering logic, simulated alert storms, and the noise report."""

from datetime import UTC, datetime, timedelta

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.models import utcnow
from app.modules.alerts import evaluator
from app.modules.alerts.models import Alert, AlertRule
from app.modules.correlation.clustering import (
    Target,
    cluster_alerts,
    compression_ratio,
    host_of,
    metric_correlation,
    structural_reason,
)
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.monitors.models import Monitor
from app.modules.servers.models import MetricPoint, Server

T0 = datetime(2026, 12, 4, 12, 0, tzinfo=UTC)


def srv(name, *tags, host=None):
    return Target("server", name, frozenset(tags), frozenset({host or name}))


def app_(name, host):
    return Target("monitor", name, frozenset(), frozenset({host}))


def frame(*alerts):
    """alerts: (minutes after T0, Target)."""
    return pd.DataFrame(
        {
            "id": [f"a{i}" for i in range(len(alerts))],
            "started_at": [T0 + timedelta(minutes=m) for m, _ in alerts],
            "target": [t for _, t in alerts],
        }
    )


def groups(result):
    """{cluster: sorted alert ids}, as a sorted list for easy comparison."""
    return sorted(sorted(ids) for ids in result.groupby("cluster")["id"].apply(list))


# --- Clustering (pure) -------------------------------------------------------------------


def test_simulated_storm_on_tagged_servers_becomes_one_group_with_earliest_trigger():
    rng = np.random.default_rng(1)
    servers = [srv(f"pay-{i}", "payments") for i in range(5)]
    # 40 alerts over ~8 minutes, never more than 1 minute apart: a classic alert storm.
    minutes = np.cumsum(rng.uniform(0.05, 0.2, 40)) + 0.5
    storm = [(float(m), servers[i % 5]) for i, m in enumerate(minutes)]
    result = cluster_alerts(frame((0, servers[3]), *storm))

    assert result["cluster"].nunique() == 1
    trigger = result[result.is_trigger]
    assert list(trigger["id"]) == ["a0"]  # the very first alert is the probable root cause
    assert (result["trigger_id"] == "a0").all()
    assert compression_ratio(len(result), result["cluster"].nunique()) == 41.0


def test_unrelated_alerts_at_the_same_time_stay_separate():
    result = cluster_alerts(
        frame(
            (0, srv("pay-1", "payments")),
            (0.5, srv("mail-1", "email")),
            (1, srv("pay-2", "payments")),
        )
    )
    assert groups(result) == [["a0", "a2"], ["a1"]]
    assert set(result[result.is_trigger]["id"]) == {"a0", "a1"}


def test_two_storms_more_than_5_minutes_apart_are_two_groups():
    db1 = srv("db-1")
    result = cluster_alerts(frame((0, db1), (2, db1), (9, db1), (10, db1)))
    assert groups(result) == [["a0", "a1"], ["a2", "a3"]]


def test_rolling_window_chains_a_long_storm():
    pay = [srv(f"pay-{i}", "payments") for i in range(4)]
    # 0, 4, 8, 12 minutes: each within 5 minutes of the previous one.
    result = cluster_alerts(frame(*[(4 * i, pay[i]) for i in range(4)]))
    assert result["cluster"].nunique() == 1


def test_an_unrelated_alert_in_between_does_not_bridge_two_groups():
    db1 = srv("db-1")
    result = cluster_alerts(frame((0, db1), (4, srv("web-9", "frontend")), (8, db1)))
    assert result["cluster"].nunique() == 3


def test_application_on_a_server_host_is_related():
    server = srv("web-1", host="shop.example.com")
    result = cluster_alerts(frame((0, server), (1, app_("Shop", "shop.example.com"))))
    assert result["cluster"].nunique() == 1
    assert structural_reason(server, app_("Shop", "shop.example.com")) == (
        "application runs on host 'shop.example.com'"
    )
    assert structural_reason(server, app_("Blog", "blog.example.com")) is None


def test_custom_relatedness_rule_is_used():
    a, b = srv("a"), srv("b")
    result = cluster_alerts(frame((0, a), (1, b)), related=lambda x, y: "always")
    assert result["cluster"].nunique() == 1


def test_empty_input():
    result = cluster_alerts(pd.DataFrame(columns=["id", "started_at", "target"]))
    assert result.empty
    assert compression_ratio(0, 0) is None


def test_host_of():
    assert host_of("https://Shop.Example.com:8443/pay?x=1") == "shop.example.com"
    assert host_of("not a url") is None


def test_metric_correlation():
    t = pd.date_range(T0, periods=10, freq="1min")
    rising = pd.Series(np.linspace(20, 95, 10), index=t)
    noisy_rise = rising + np.random.default_rng(2).normal(0, 2, 10)
    assert metric_correlation(rising, noisy_rise) > 0.95
    assert metric_correlation(rising, rising[::-1].set_axis(t)) < -0.95
    assert metric_correlation(rising, pd.Series(50.0, index=t)) is None  # flat line
    assert metric_correlation(rising[:3], noisy_rise[:3]) is None  # too few points


# --- Live grouping through the real alert evaluator ------------------------------------------


@pytest.fixture
def db(alice):
    # These tests create more servers than the Free plan allows.
    client, org_id = alice
    upgraded = client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "business"})
    assert upgraded.status_code == 200, upgraded.text
    with SessionLocal() as session:
        yield session


def notify(alert_id, event):
    pass


def make_server(client, org_id, name, tags=()):
    body = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": name, "tags": list(tags)})
    return body.json()["server"]["id"]


def cpu_rule(client, org_id, server_id, **overrides):
    body = {
        "name": "CPU high",
        "target_type": "server",
        "server_id": str(server_id),
        "metric": "cpu_percent",
        "operator": "gt",
        "threshold": 90,
        "aggregation": "max",
        "window_seconds": 3600,
        "severity": "critical",
    } | overrides
    response = client.post(f"/api/v1/orgs/{org_id}/alert-rules", json=body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def add_cpu(db, server_id, values, end=None):
    """One point per minute, the last one at `end`."""
    server = db.get(Server, server_id)
    end = end or utcnow()
    for i, value in enumerate(values):
        db.add(
            MetricPoint(
                server_id=server.id,
                org_id=server.org_id,
                recorded_at=end - timedelta(minutes=len(values) - 1 - i),
                cpu_percent=float(value),
            )
        )
    db.commit()


def fire(db, rule_id, now):
    db.expire_all()
    return evaluator.evaluate_rule(db, db.get(AlertRule, rule_id), notify, now)


def incidents(db, org_id=None):
    db.expire_all()
    stmt = select(Incident).order_by(Incident.created_at)
    if org_id:
        stmt = stmt.where(Incident.org_id == org_id)
    return list(db.scalars(stmt))


def alerts_of(db, incident):
    return list(db.scalars(select(Alert).where(Alert.incident_id == incident.id)))


@pytest.fixture
def storm(alice, db):
    """5 'payments' servers whose CPU alerts fire one per minute: a simulated alert storm."""
    client, org_id = alice
    now = utcnow()
    rules = []
    for i in range(5):
        sid = make_server(client, org_id, f"pay-{i}", tags=["payments", f"node-{i}"])
        add_cpu(db, sid, [95], end=now - timedelta(minutes=10))
        rules.append(cpu_rule(client, org_id, sid))
    for i, rule_id in enumerate(rules):
        assert fire(db, rule_id, now + timedelta(minutes=i)) == "firing"
    return rules, now


def test_alert_storm_becomes_one_incident(alice, db, storm):
    client, org_id = alice
    (incident,) = incidents(db)
    assert len(alerts_of(db, incident)) == 5
    events = db.scalars(
        select(IncidentEvent.body).where(
            IncidentEvent.incident_id == incident.id, IncidentEvent.type == "alert_fired"
        )
    ).all()
    assert len(events) == 4 and all("grouped: shared tag 'payments'" in e for e in events)

    detail = client.get(f"/api/v1/orgs/{org_id}/incidents/{incident.id}").json()
    first = min(detail["alerts"], key=lambda a: a["started_at"])
    assert detail["trigger_alert_id"] == first["id"]
    assert "pay-0" in first["message"]


def test_grouped_incident_resolves_only_when_every_alert_recovers(alice, db, storm):
    rules, now = storm
    for rule_id in rules[:4]:
        db.expire_all()
        db.get(AlertRule, rule_id).window_seconds = 60  # no recent data -> recovers
        db.commit()
        fire(db, rule_id, now + timedelta(minutes=30))
    assert incidents(db)[0].status == "open"
    db.get(AlertRule, rules[4]).window_seconds = 60
    db.commit()
    fire(db, rules[4], now + timedelta(minutes=30))
    assert incidents(db)[0].status == "resolved"


def test_unrelated_server_gets_its_own_incident(alice, db, storm):
    client, org_id = alice
    rules, now = storm
    sid = make_server(client, org_id, "mail-1", tags=["email"])
    add_cpu(db, sid, [97], end=now - timedelta(minutes=10))
    fire(db, cpu_rule(client, org_id, sid), now + timedelta(minutes=2))
    assert len(incidents(db)) == 2


def test_related_alert_after_the_window_opens_a_new_incident(alice, db, storm):
    client, org_id = alice
    rules, now = storm
    sid = make_server(client, org_id, "pay-late", tags=["payments"])
    add_cpu(db, sid, [97], end=now - timedelta(minutes=10))
    # The last storm alert fired at now+4 min; this one is 6 minutes later.
    fire(db, cpu_rule(client, org_id, sid), now + timedelta(minutes=10))
    assert len(incidents(db)) == 2


def test_servers_whose_cpu_moves_together_are_grouped(alice, db):
    client, org_id = alice
    now = utcnow()
    a = make_server(client, org_id, "api-1")
    b = make_server(client, org_id, "worker-1")
    add_cpu(db, a, [20, 30, 45, 60, 75, 85, 92, 96], end=now)
    add_cpu(db, b, [25, 33, 50, 62, 70, 88, 91, 97], end=now)
    fire(db, cpu_rule(client, org_id, a), now)
    fire(db, cpu_rule(client, org_id, b), now + timedelta(seconds=30))

    (incident,) = incidents(db)
    body = db.scalar(
        select(IncidentEvent.body).where(
            IncidentEvent.incident_id == incident.id, IncidentEvent.type == "alert_fired"
        )
    )
    assert "grouped: CPU moved together (correlation" in body


def test_server_cpu_that_does_not_move_together_is_not_grouped(alice, db):
    client, org_id = alice
    now = utcnow()
    a = make_server(client, org_id, "api-1")
    b = make_server(client, org_id, "batch-1")
    add_cpu(db, a, [20, 30, 45, 60, 75, 85, 92, 96], end=now)
    add_cpu(db, b, [96, 30, 95, 20, 94, 25, 93, 97], end=now)
    fire(db, cpu_rule(client, org_id, a), now)
    fire(db, cpu_rule(client, org_id, b), now + timedelta(seconds=30))
    assert len(incidents(db)) == 2


def test_application_down_joins_its_server_incident(alice, db):
    client, org_id = alice
    now = utcnow()
    sid = make_server(client, org_id, "web-1")
    db.get(Server, sid).hostname = "shop.example.com"
    add_cpu(db, sid, [99], end=now)
    fire(db, cpu_rule(client, org_id, sid), now)

    monitor_id = client.post(
        f"/api/v1/orgs/{org_id}/monitors", json={"name": "Shop", "url": "https://shop.example.com"}
    ).json()["id"]
    db.get(Monitor, monitor_id).current_status = "down"
    db.commit()
    down_rule = client.post(
        f"/api/v1/orgs/{org_id}/alert-rules",
        json={
            "name": "Shop down",
            "target_type": "monitor",
            "monitor_id": monitor_id,
            "metric": "status_down",
            "severity": "critical",
        },
    ).json()["id"]
    fire(db, down_rule, now + timedelta(minutes=1))

    (incident,) = incidents(db)
    assert incident.server_id is not None  # the server's alert came first: it is the trigger
    assert len(alerts_of(db, incident)) == 2


def test_alerts_are_never_grouped_across_organisations(alice, bob, db):
    now = utcnow()
    for client, org_id in (alice, bob):
        sid = make_server(client, org_id, "pay-1", tags=["payments"])
        add_cpu(db, sid, [99], end=now)
        fire(db, cpu_rule(client, org_id, sid), now)
    assert len(incidents(db, alice[1])) == 1
    assert len(incidents(db, bob[1])) == 1


# --- Noise report ---------------------------------------------------------------------------


def test_noise_report(alice, db, storm):
    client, org_id = alice
    rules, now = storm
    # A flapping warning alert on another server: fires and recovers within 2 minutes.
    sid = make_server(client, org_id, "flappy", tags=["misc"])
    add_cpu(db, sid, [95], end=now)
    warn = cpu_rule(client, org_id, sid, severity="warning", window_seconds=120)
    fire(db, warn, now + timedelta(minutes=1))
    fire(db, warn, now + timedelta(minutes=3))
    # Resolve the storm incident 30 minutes after it opened.
    (incident,) = incidents(db)
    incident.status, incident.resolved_at = "resolved", incident.created_at + timedelta(minutes=30)
    db.commit()

    # The simulated storm fired at "now" + a few minutes, so end the report an hour later.
    to = (now + timedelta(hours=1)).isoformat().replace("+00:00", "Z")
    body = client.get(f"/api/v1/orgs/{org_id}/reports/noise", params={"to": to}).json()
    assert body["raw_alerts"] == 6
    assert body["alerts_in_incidents"] == 5
    assert body["incidents"] == 1
    assert body["compression_ratio"] == 5.0
    assert body["noise_reduction_percent"] == 80.0
    assert body["alert_groups"] == 2  # the storm + the unrelated flapping alert
    assert body["group_compression_ratio"] == 3.0
    assert body["resolved_incidents"] == 1
    assert body["mean_time_to_resolve_seconds"] == pytest.approx(1800, abs=1)
    top = {s["name"]: s for s in body["top_noisy_services"]}
    assert len(top) == 5  # top 5 of the 6 alerting servers
    flappy = top.get("flappy") or next(
        s for s in body["top_noisy_services"] if s["flapping_alerts"]
    )
    assert flappy["flapping_alerts"] == 1 and flappy["incidents"] == 0


def test_noise_report_is_isolated_and_handles_no_data(alice, bob, db, storm):
    _, alice_org = alice
    bob_client, bob_org = bob
    assert bob_client.get(f"/api/v1/orgs/{alice_org}/reports/noise").status_code == 404
    body = bob_client.get(f"/api/v1/orgs/{bob_org}/reports/noise").json()
    assert body["raw_alerts"] == 0 and body["incidents"] == 0
    assert body["compression_ratio"] is None and body["top_noisy_services"] == []
    bad = bob_client.get(f"/api/v1/orgs/{bob_org}/reports/noise?from=2026-01-01T00:00:00Z")
    assert bad.status_code in (400, 422)  # more than 90 days
