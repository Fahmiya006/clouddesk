"""Organisation management, role-based access control and data isolation."""

import pytest

from tests.conftest import register_and_login


def add_member(client, org_id, email, role):
    return client.post(f"/api/v1/orgs/{org_id}/members", json={"email": email, "role": role})


@pytest.fixture
def team(make_client, alice):
    """Alice's org with Bob as admin, Carol as member and Dave as viewer."""
    alice_client, org_id = alice
    clients = {"alice": alice_client}
    for name, role in [("bob", "admin"), ("carol", "member"), ("dave", "viewer")]:
        c = make_client()
        register_and_login(c, f"{name}@example.com", name.title())
        assert add_member(alice_client, org_id, f"{name}@example.com", role).status_code == 201
        clients[name] = c
    return clients, org_id


def test_create_org_makes_caller_owner(alice):
    client, _ = alice

    response = client.post("/api/v1/orgs", json={"name": "Acme Inc"})

    assert response.status_code == 201
    assert response.json()["slug"] == "acme-inc"
    assert response.json()["role"] == "owner"
    assert len(client.get("/api/v1/me").json()["organizations"]) == 2


def test_outsider_gets_404_for_another_org(alice, bob):
    _, alice_org = alice
    bob_client, _ = bob

    for path in ["", "/members", "/servers", "/monitors"]:
        response = bob_client.get(f"/api/v1/orgs/{alice_org}{path}")
        assert response.status_code == 404, path
    assert bob_client.patch(f"/api/v1/orgs/{alice_org}", json={"name": "x"}).status_code == 404


def test_members_list_shows_roles(team):
    clients, org_id = team

    members = clients["dave"].get(f"/api/v1/orgs/{org_id}/members").json()

    assert {m["email"]: m["role"] for m in members} == {
        "alice@example.com": "owner",
        "bob@example.com": "admin",
        "carol@example.com": "member",
        "dave@example.com": "viewer",
    }


def test_viewer_can_read_but_not_write(team):
    clients, org_id = team
    viewer = clients["dave"]

    assert viewer.get(f"/api/v1/orgs/{org_id}/servers").status_code == 200
    response = viewer.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "forbidden"


def test_member_can_create_resources_but_not_manage_people(team, make_client):
    clients, org_id = team
    member = clients["carol"]
    register_and_login(make_client(), "erin@example.com", "Erin")

    assert member.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"}).status_code == 201
    assert add_member(member, org_id, "erin@example.com", "viewer").status_code == 403
    assert member.patch(f"/api/v1/orgs/{org_id}", json={"name": "New"}).status_code == 403


def test_admin_can_manage_members_but_not_owners(team):
    clients, org_id = team
    admin = clients["bob"]
    carol_id = next(
        m["user_id"]
        for m in admin.get(f"/api/v1/orgs/{org_id}/members").json()
        if m["email"] == "carol@example.com"
    )

    promote = admin.patch(f"/api/v1/orgs/{org_id}/members/{carol_id}", json={"role": "admin"})
    make_owner = admin.patch(f"/api/v1/orgs/{org_id}/members/{carol_id}", json={"role": "owner"})

    assert promote.status_code == 200
    assert promote.json()["role"] == "admin"
    assert make_owner.status_code == 403


def test_only_owner_can_delete_org(team):
    clients, org_id = team

    assert clients["bob"].delete(f"/api/v1/orgs/{org_id}").status_code == 403
    assert clients["alice"].delete(f"/api/v1/orgs/{org_id}").status_code == 204
    assert clients["alice"].get(f"/api/v1/orgs/{org_id}").status_code == 404


def test_last_owner_cannot_leave_or_be_demoted(alice):
    client, org_id = alice
    me = client.get("/api/v1/me").json()["id"]

    assert client.delete(f"/api/v1/orgs/{org_id}/members/{me}").status_code == 409
    demote = client.patch(f"/api/v1/orgs/{org_id}/members/{me}", json={"role": "admin"})
    assert demote.status_code == 409


def test_member_can_leave_org(team):
    clients, org_id = team
    carol = clients["carol"]
    carol_id = carol.get("/api/v1/me").json()["id"]

    assert carol.delete(f"/api/v1/orgs/{org_id}/members/{carol_id}").status_code == 204
    assert carol.get(f"/api/v1/orgs/{org_id}").status_code == 404


def test_adding_unknown_or_existing_member(alice, bob):
    client, org_id = alice

    assert add_member(client, org_id, "ghost@example.com", "member").status_code == 404
    assert add_member(client, org_id, "bob@example.com", "member").status_code == 201
    assert add_member(client, org_id, "bob@example.com", "member").status_code == 409
