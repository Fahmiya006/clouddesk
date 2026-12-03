"""Server registration, agent keys and the agent ingest endpoints."""

from datetime import UTC, datetime, timedelta

import pytest


def now_iso(offset_minutes: int = 0) -> str:
    return (datetime.now(UTC) + timedelta(minutes=offset_minutes)).isoformat()


def point(**overrides):
    data = {
        "recorded_at": now_iso(),
        "cpu_percent": 23.5,
        "memory_percent": 61.0,
        "disk_percent": 40.2,
        "load_1m": 0.42,
        "net_in_bytes_per_sec": 120400,
        "net_out_bytes_per_sec": 98000,
    }
    return data | overrides


@pytest.fixture
def server(alice):
    """A server in Alice's org. Returns (server_json, agent_key)."""
    client, org_id = alice
    response = client.post(
        f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1", "tags": ["production"]}
    )
    assert response.status_code == 201
    body = response.json()
    return body["server"], body["agent_key"]


def agent_headers(key: str) -> dict:
    return {"Authorization": f"Bearer {key}"}


def test_create_server_returns_agent_key_once(alice, server):
    client, org_id = alice
    created, key = server

    assert key.startswith("cd_agent_")
    assert created["status"] == "pending"
    fetched = client.get(f"/api/v1/orgs/{org_id}/servers/{created['id']}").json()
    assert "agent_key" not in fetched


def test_update_and_delete_server(alice, server):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/servers/{server[0]['id']}"

    updated = client.patch(url, json={"name": "web-2", "tags": ["db"]})
    assert updated.status_code == 200
    assert updated.json()["name"] == "web-2"
    assert updated.json()["tags"] == ["db"]

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_other_org_cannot_touch_server(server, bob):
    bob_client, bob_org = bob
    server_id = server[0]["id"]

    # Even using his OWN org in the URL, Bob can't reach Alice's server.
    url = f"/api/v1/orgs/{bob_org}/servers/{server_id}"
    assert bob_client.get(url).status_code == 404
    assert bob_client.patch(url, json={"name": "hacked"}).status_code == 404
    assert bob_client.delete(url).status_code == 404
    assert bob_client.get(f"/api/v1/orgs/{bob_org}/servers").json()["items"] == []


def test_server_list_is_paginated(alice):
    client, org_id = alice
    for i in range(3):
        client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": f"web-{i}"})

    first = client.get(f"/api/v1/orgs/{org_id}/servers?limit=2").json()
    second = client.get(
        f"/api/v1/orgs/{org_id}/servers?limit=2&cursor={first['next_cursor']}"
    ).json()

    assert [s["name"] for s in first["items"]] == ["web-0", "web-1"]
    assert first["has_more"] is True
    assert [s["name"] for s in second["items"]] == ["web-2"]
    assert second["has_more"] is False


def test_heartbeat_updates_server(alice, server, make_client):
    client, org_id = alice
    created, key = server

    response = make_client().post(
        "/api/v1/ingest/heartbeat",
        headers=agent_headers(key),
        json={
            "hostname": "web-1.example.com",
            "os": "Ubuntu 24.04.1 LTS",
            "agent_version": "0.1.0",
            "uptime_seconds": 1234,
            "os_details": {"system": "Linux", "release": "6.8.0", "machine": "x86_64"},
        },
    )

    assert response.status_code == 202
    assert response.json() == {"accepted": 1}
    fetched = client.get(f"/api/v1/orgs/{org_id}/servers/{created['id']}").json()
    assert fetched["hostname"] == "web-1.example.com"
    assert fetched["status"] == "online"


def test_ingest_rejects_missing_or_bad_keys(make_client):
    agent = make_client()
    body = {"batch_id": "b1", "points": [point()]}

    assert agent.post("/api/v1/ingest/metrics", json=body).status_code == 401
    bad = agent.post("/api/v1/ingest/metrics", json=body, headers=agent_headers("cd_agent_nope"))
    assert bad.status_code == 401


def test_metrics_are_stored_and_repeated_batches_ignored(server, make_client):
    _, key = server
    agent = make_client()
    body = {"batch_id": "batch-1", "points": [point(), point(cpu_percent=50)]}

    first = agent.post("/api/v1/ingest/metrics", json=body, headers=agent_headers(key))
    repeat = agent.post("/api/v1/ingest/metrics", json=body, headers=agent_headers(key))

    assert first.status_code == 202
    assert first.json() == {"accepted": 2}
    assert repeat.json() == {"accepted": 0}


@pytest.mark.parametrize(
    "bad_point",
    [
        point(cpu_percent=150),
        point(net_in_bytes_per_sec=-1),
        point(recorded_at=now_iso(offset_minutes=30)),
        point(recorded_at="2026-12-03T17:20:00"),  # no time zone
    ],
)
def test_invalid_metric_points_are_rejected(server, make_client, bad_point):
    _, key = server
    body = {"batch_id": "b1", "points": [bad_point]}

    response = make_client().post("/api/v1/ingest/metrics", json=body, headers=agent_headers(key))

    assert response.status_code == 422


def test_batch_size_is_limited_to_100_points(server, make_client):
    _, key = server
    body = {"batch_id": "big", "points": [point() for _ in range(101)]}

    response = make_client().post("/api/v1/ingest/metrics", json=body, headers=agent_headers(key))

    assert response.status_code == 422


def test_rotating_key_revokes_the_old_one(alice, server, make_client):
    client, org_id = alice
    created, old_key = server
    beat = {"hostname": "web-1"}

    rotated = client.post(f"/api/v1/orgs/{org_id}/servers/{created['id']}/rotate-key")
    new_key = rotated.json()["agent_key"]

    agent = make_client()
    assert (
        agent.post(
            "/api/v1/ingest/heartbeat", json=beat, headers=agent_headers(old_key)
        ).status_code
        == 401
    )
    assert (
        agent.post(
            "/api/v1/ingest/heartbeat", json=beat, headers=agent_headers(new_key)
        ).status_code
        == 202
    )
