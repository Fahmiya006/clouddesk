"""Plans: the Free server limit, usage, plan changes and their permissions."""

import pytest

from app.core.config import get_settings
from app.modules.billing.plans import PLANS


def add_server(client, org_id, name):
    return client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": name})


def test_new_org_is_on_free_with_usage(alice):
    client, org_id = alice
    body = client.get(f"/api/v1/orgs/{org_id}/billing").json()

    assert body["plan"]["id"] == "free"
    assert body["usage"] == {"servers": 0, "max_servers": PLANS["free"].max_servers}
    assert [p["id"] for p in body["plans"]] == ["free", "pro", "business"]
    assert body["can_change_plan"] is True  # tests run outside production


def test_free_plan_blocks_the_server_after_the_limit(alice):
    client, org_id = alice
    limit = PLANS["free"].max_servers
    for i in range(limit):
        assert add_server(client, org_id, f"web-{i}").status_code == 201

    blocked = add_server(client, org_id, "one-too-many")
    assert blocked.status_code == 402
    assert blocked.json()["error"]["code"] == "plan_limit_reached"
    assert client.get(f"/api/v1/orgs/{org_id}/billing").json()["usage"]["servers"] == limit

    # Deleting a server frees a slot again.
    first = client.get(f"/api/v1/orgs/{org_id}/servers").json()["items"][0]["id"]
    assert client.delete(f"/api/v1/orgs/{org_id}/servers/{first}").status_code == 204
    assert add_server(client, org_id, "web-again").status_code == 201


def test_upgrading_raises_the_limit_and_downgrade_is_refused_when_over(alice):
    client, org_id = alice
    for i in range(PLANS["free"].max_servers):
        add_server(client, org_id, f"web-{i}")

    upgraded = client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "pro"})
    assert upgraded.status_code == 200
    assert upgraded.json()["plan"]["id"] == "pro"
    assert add_server(client, org_id, "extra").status_code == 201
    assert client.get(f"/api/v1/orgs/{org_id}").json()["plan"] == "pro"

    downgrade = client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "free"})
    assert downgrade.status_code == 409


def test_unknown_plan_is_rejected(alice):
    client, org_id = alice
    response = client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "unlimited"})
    assert response.status_code == 422


def test_only_the_owner_changes_the_plan(alice, bob):
    client, org_id = alice
    bob_client, _ = bob
    added = client.post(
        f"/api/v1/orgs/{org_id}/members", json={"email": "bob@example.com", "role": "admin"}
    )
    assert added.status_code == 201

    assert bob_client.get(f"/api/v1/orgs/{org_id}/billing").status_code == 200
    response = bob_client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "pro"})
    assert response.status_code == 403


@pytest.fixture
def self_serve_off(monkeypatch):
    monkeypatch.setattr(get_settings(), "billing_self_serve", False)
    monkeypatch.setattr(get_settings(), "billing_contact_email", "sales@example.com")


def test_plan_switch_is_off_when_self_serve_is_off(alice, self_serve_off):
    client, org_id = alice
    body = client.get(f"/api/v1/orgs/{org_id}/billing").json()
    assert body["can_change_plan"] is False
    assert body["contact_email"] == "sales@example.com"

    response = client.put(f"/api/v1/orgs/{org_id}/billing/plan", json={"plan": "business"})
    assert response.status_code == 403
