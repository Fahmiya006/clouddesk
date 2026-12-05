"""Tenant isolation (IDOR) audit, run as tests.

Three layers:
1. Coverage guard: every API route is either public on purpose (allow-list below) or
   scoped to an organisation through require_role(), which checks the caller's
   membership from the user ID in their signed JWT. A new endpoint that forgets the
   check fails this test.
2. Foreign org: Bob calls EVERY org-scoped route (every method) with Alice's org_id
   and Alice's object IDs. Each must answer 404, as if the org didn't exist.
3. Foreign objects in Bob's own org: Bob uses his own org_id but Alice's server,
   monitor, rule, alert and incident IDs (in the path, in filters and in bodies).
   He must never read, change or attach to them.
"""

import re

import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from sqlalchemy import select

from app.core.database import SessionLocal
from app.core.models import utcnow
from app.main import API_ROUTERS
from app.modules.alerts.models import Alert, AlertRule
from app.modules.incidents import service as incidents
from app.modules.orgs.dependencies import require_role
from app.modules.servers.models import Server

PREFIX = "/api/v1"

# Routes that are NOT org-scoped, on purpose, and how each one is protected instead.
PUBLIC_OR_USER_SCOPED = {
    ("GET", "/health/live"),  # no data
    ("GET", "/health/ready"),  # no data
    ("POST", "/auth/register"),
    ("POST", "/auth/login"),
    ("POST", "/auth/refresh"),
    ("POST", "/auth/logout"),
    ("GET", "/me"),  # the caller's own profile and memberships
    ("PATCH", "/me"),
    ("POST", "/orgs"),  # creates a new org owned by the caller
    ("POST", "/ingest/heartbeat"),  # agent key -> exactly one server
    ("POST", "/ingest/metrics"),
}


def _uses_require_role(dependant) -> bool:
    for dep in dependant.dependencies:
        call = dep.call
        if getattr(call, "__qualname__", "").startswith(require_role.__qualname__):
            return True
        if _uses_require_role(dep):
            return True
    return False


def _api_routes(_app=None):
    """Every API route, with its path relative to /api/v1 (e.g. /orgs/{org_id}/servers)."""
    for router in API_ROUTERS:
        for route in router.routes:
            if isinstance(route, APIRoute | APIWebSocketRoute):
                yield route


def test_every_route_is_org_scoped_or_explicitly_public(db_app):
    unprotected = []
    for route in _api_routes(db_app):
        path = route.path
        methods = getattr(route, "methods", None) or {"WS"}
        for method in methods:
            if (method, path) in PUBLIC_OR_USER_SCOPED:
                continue
            if isinstance(route, APIWebSocketRoute):
                continue  # websockets authenticate inside the handler; tested separately
            if "{org_id}" not in route.path or not _uses_require_role(route.dependant):
                unprotected.append(f"{method} {path}")
    assert unprotected == [], f"Routes without an org membership check: {unprotected}"


# --- Fixtures: Alice owns real data; Bob is an unrelated tenant ---------------------


@pytest.fixture
def alice_data(alice):
    client, org_id = alice
    base = f"/api/v1/orgs/{org_id}"
    server = client.post(f"{base}/servers", json={"name": "alice-db", "tags": ["prod"]}).json()
    server_id = server["server"]["id"]
    monitor = client.post(
        f"{base}/monitors", json={"name": "Alice site", "url": "https://alice.example.com"}
    ).json()
    rule = client.post(
        f"{base}/alert-rules",
        json={
            "name": "CPU high",
            "target_type": "server",
            "server_id": server_id,
            "metric": "cpu_percent",
            "threshold": 90,
        },
    ).json()
    # A firing alert and an incident, made the same way the evaluator makes them.
    with SessionLocal() as db:
        rule_row = db.get(AlertRule, rule["id"])
        alert = Alert(
            org_id=rule_row.org_id,
            rule_id=rule_row.id,
            status="firing",
            severity="critical",
            started_at=utcnow(),
            message="CPU 99%",
            triggered_value=99.0,
        )
        db.add(alert)
        db.flush()
        incident = incidents.open_or_join_incident(db, alert, "CPU high", None, rule_row.server_id)
        db.commit()
        alert_id, incident_id = str(alert.id), str(incident.id)
    me = client.get("/api/v1/me").json()
    return {
        "org_id": org_id,
        "server_id": server_id,
        "monitor_id": monitor["id"],
        "rule_id": rule["id"],
        "alert_id": alert_id,
        "incident_id": incident_id,
        "user_id": me["id"],
        "agent_key": server["agent_key"],
    }


def _fill(path: str, ids: dict) -> str:
    return re.sub(r"\{(\w+)\}", lambda m: ids[m.group(1)], path)


def test_foreign_org_is_invisible_on_every_route(db_app, alice_data, bob):
    bob_client, _ = bob
    checked = 0
    for route in _api_routes(db_app):
        if not isinstance(route, APIRoute) or "{org_id}" not in route.path:
            continue
        url = PREFIX + _fill(route.path, alice_data)
        for method in route.methods:
            response = bob_client.request(method, url, json={})
            assert response.status_code == 404, f"{method} {url} -> {response.status_code}"
            checked += 1
    assert checked > 40  # sanity: the loop really covered the API


def test_alice_data_is_untouched_after_bobs_attempts(alice, alice_data, bob):
    bob_client, _ = bob
    for path in (
        "servers/{server_id}",
        "monitors/{monitor_id}",
        "alert-rules/{rule_id}",
        "incidents/{incident_id}",
    ):
        bob_client.delete(_fill(f"/api/v1/orgs/{{org_id}}/{path}", alice_data))
    alice_client, org_id = alice
    for path in ("servers/{server_id}", "monitors/{monitor_id}", "alert-rules/{rule_id}"):
        url = _fill(f"/api/v1/orgs/{{org_id}}/{path}", alice_data)
        assert alice_client.get(url).status_code == 200


OBJECT_ROUTES = [
    ("GET", "servers/{server_id}"),
    ("PATCH", "servers/{server_id}"),
    ("DELETE", "servers/{server_id}"),
    ("POST", "servers/{server_id}/rotate-key"),
    ("GET", "servers/{server_id}/metrics"),
    ("GET", "monitors/{monitor_id}"),
    ("PATCH", "monitors/{monitor_id}"),
    ("DELETE", "monitors/{monitor_id}"),
    ("POST", "monitors/{monitor_id}/pause"),
    ("POST", "monitors/{monitor_id}/resume"),
    ("GET", "monitors/{monitor_id}/uptime"),
    ("GET", "monitors/{monitor_id}/response-times"),
    ("GET", "monitors/{monitor_id}/results"),
    ("GET", "alert-rules/{rule_id}"),
    ("PATCH", "alert-rules/{rule_id}"),
    ("DELETE", "alert-rules/{rule_id}"),
    ("POST", "alert-rules/{rule_id}/mute"),
    ("POST", "alert-rules/{rule_id}/unmute"),
    ("GET", "alerts/{alert_id}"),
    ("GET", "incidents/{incident_id}"),
    ("GET", "incidents/{incident_id}/events"),
    ("POST", "incidents/{incident_id}/acknowledge"),
    ("POST", "incidents/{incident_id}/resolve"),
    ("PATCH", "members/{user_id}"),
    ("DELETE", "members/{user_id}"),
]

BODIES = {
    "PATCH servers/{server_id}": {"name": "pwned"},
    "PATCH monitors/{monitor_id}": {"name": "pwned"},
    "PATCH alert-rules/{rule_id}": {"name": "pwned"},
    "POST alert-rules/{rule_id}/mute": {"until": "2099-01-01T00:00:00Z"},
    "PATCH members/{user_id}": {"role": "viewer"},
}


@pytest.mark.parametrize(("method", "path"), OBJECT_ROUTES)
def test_foreign_object_ids_inside_own_org_are_404(alice_data, bob, method, path):
    bob_client, bob_org = bob
    ids = alice_data | {"org_id": bob_org}
    url = _fill(f"/api/v1/orgs/{{org_id}}/{path}", ids)
    body = BODIES.get(f"{method} {path}")
    response = bob_client.request(method, url, json=body)
    assert response.status_code == 404, f"{method} {url} -> {response.status_code}"


def test_foreign_ids_in_filters_return_nothing(alice_data, bob):
    bob_client, bob_org = bob
    base = f"/api/v1/orgs/{bob_org}"
    sid, mid, rid = alice_data["server_id"], alice_data["monitor_id"], alice_data["rule_id"]

    assert bob_client.get(f"{base}/alert-rules?server_id={sid}").json()["items"] == []
    assert bob_client.get(f"{base}/alert-rules?monitor_id={mid}").json()["items"] == []
    assert bob_client.get(f"{base}/alerts?rule_id={rid}").json()["items"] == []
    assert bob_client.get(f"{base}/logs?server_id={sid}").json()["items"] == []
    assert bob_client.get(f"{base}/logs?monitor_id={mid}").json()["items"] == []
    infra = bob_client.get(f"{base}/reports/infrastructure?server_id={sid}").json()
    assert infra["items"] == []
    uptime = bob_client.get(f"{base}/reports/uptime?monitor_id={mid}").json()
    assert uptime["items"] == []


def test_cannot_attach_rule_to_another_orgs_server_or_monitor(alice_data, bob):
    bob_client, bob_org = bob
    url = f"/api/v1/orgs/{bob_org}/alert-rules"
    server_rule = {
        "name": "x",
        "target_type": "server",
        "server_id": alice_data["server_id"],
        "metric": "cpu_percent",
        "threshold": 50,
    }
    monitor_rule = {
        "name": "x",
        "target_type": "monitor",
        "monitor_id": alice_data["monitor_id"],
        "metric": "status_down",
    }
    assert bob_client.post(url, json=server_rule).status_code == 404
    assert bob_client.post(url, json=monitor_rule).status_code == 404
    with SessionLocal() as db:
        bob_rules = db.scalars(select(AlertRule).where(AlertRule.org_id == bob_org)).all()
        assert bob_rules == []


def test_org_from_url_cannot_be_spoofed_by_body_fields(alice_data, bob):
    """Bodies never choose the tenant: an org_id in the JSON is ignored."""
    bob_client, bob_org = bob
    response = bob_client.post(
        f"/api/v1/orgs/{bob_org}/servers",
        json={"name": "sneaky", "org_id": alice_data["org_id"]},
    )
    assert response.status_code == 201
    with SessionLocal() as db:
        created = db.get(Server, response.json()["server"]["id"])
        assert str(created.org_id) == bob_org


def test_removed_member_loses_access_immediately(alice, bob):
    """Access is checked against current membership on every request, not baked
    into the (15 minute) access token."""
    alice_client, org_id = alice
    bob_client, _ = bob
    assert (
        alice_client.post(
            f"/api/v1/orgs/{org_id}/members", json={"email": "bob@example.com", "role": "viewer"}
        ).status_code
        == 201
    )
    assert bob_client.get(f"/api/v1/orgs/{org_id}/servers").status_code == 200

    bob_id = bob_client.get("/api/v1/me").json()["id"]
    assert alice_client.delete(f"/api/v1/orgs/{org_id}/members/{bob_id}").status_code == 204
    assert bob_client.get(f"/api/v1/orgs/{org_id}/servers").status_code == 404


def test_cache_never_serves_one_tenant_to_another(alice_data, alice, bob):
    """The response cache is keyed by org_id: Bob's overview never shows Alice's server."""
    alice_client, alice_org = alice
    bob_client, bob_org = bob
    alice_overview = alice_client.get(f"/api/v1/orgs/{alice_org}/overview").json()
    bob_overview = bob_client.get(f"/api/v1/orgs/{bob_org}/overview").json()
    assert sum(alice_overview["servers"].values()) >= 1
    assert sum(bob_overview["servers"].values()) == 0


def test_alert_worker_ignores_a_rule_pointing_at_another_tenant(alice_data, bob):
    """Defense in depth: even a bad row (made with raw SQL) that points Bob's rule at
    Alice's server must not read Alice's metrics or leak her server's name."""
    from app.modules.alerts import evaluator
    from app.modules.servers.models import MetricPoint

    _, bob_org = bob
    now = utcnow()
    with SessionLocal() as db:
        db.add(
            MetricPoint(
                server_id=alice_data["server_id"],
                org_id=alice_data["org_id"],
                recorded_at=now,
                cpu_percent=99.0,
                memory_percent=50.0,
                disk_percent=50.0,
            )
        )
        rule = AlertRule(
            org_id=bob_org,
            name="sneaky",
            target_type="server",
            server_id=alice_data["server_id"],
            metric="cpu_percent",
            operator="gt",
            threshold=10,
            severity="critical",
        )
        db.add(rule)
        db.commit()
        assert evaluator.measure(db, rule, now) == (False, None, "")
        rule.metric = "server_offline"
        assert evaluator.measure(db, rule, now) == (False, None, "")
