"""Live updates: the in-memory hub, publish(), and the SSE stream endpoint."""

import asyncio
import json
import os

import pytest

from app.core import live
from app.modules.live import router as live_router
from tests.test_servers import agent_headers, point

# --- The hub (no database) --------------------------------------------------------------


def test_hub_delivers_only_to_the_events_organisation():
    async def scenario():
        hub = live.LocalHub()
        alice_q = hub.subscribe("org-a")
        bob_q = hub.subscribe("org-b")
        hub.deliver("org-a", "for alice")
        await asyncio.sleep(0)  # let call_soon_threadsafe run
        assert alice_q.get_nowait() == "for alice"
        assert bob_q.empty()
        hub.unsubscribe("org-a", alice_q)
        assert hub.subscriber_count("org-a") == 0
        assert hub.subscriber_count() == 1

    asyncio.run(scenario())


def test_slow_client_keeps_only_the_newest_events():
    async def scenario():
        hub = live.LocalHub()
        q = hub.subscribe("org")
        for i in range(live.QUEUE_SIZE + 5):
            hub.deliver("org", str(i))
        await asyncio.sleep(0)
        assert q.qsize() == live.QUEUE_SIZE
        assert q.get_nowait() == "5"  # the 5 oldest were dropped

    asyncio.run(scenario())


def test_publish_without_redis_uses_the_in_memory_hub(monkeypatch):
    monkeypatch.setattr(live, "get_redis", lambda: None)

    async def scenario():
        q = live.hub.subscribe("org-x")
        try:
            live.publish("org-x", "metrics", {"server_id": "s1"})
            await asyncio.sleep(0)
            event = json.loads(q.get_nowait())
            assert event["type"] == "metrics"
            assert event["org_id"] == "org-x"
            assert event["server_id"] == "s1"
        finally:
            live.hub.unsubscribe("org-x", q)

    asyncio.run(scenario())


def test_publish_never_raises(monkeypatch):
    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(live, "get_redis", broken)
    live.publish("org", "metrics", {})  # logged, not raised


def test_publish_falls_back_to_memory_when_redis_fails(monkeypatch):
    import redis

    class DownRedis:
        def publish(self, *args):
            raise redis.ConnectionError("down")

    monkeypatch.setattr(live, "get_redis", lambda: DownRedis())

    async def scenario():
        q = live.hub.subscribe("org-y")
        try:
            live.publish("org-y", "alert", {"alert_id": "a1"})
            await asyncio.sleep(0)
            assert json.loads(q.get_nowait())["alert_id"] == "a1"
        finally:
            live.hub.unsubscribe("org-y", q)

    asyncio.run(scenario())


@pytest.mark.skipif(not os.environ.get("REDIS_URL"), reason="needs a running Redis (REDIS_URL)")
def test_redis_pubsub_relay_reaches_the_hub():
    """With REDIS_URL set, an event published by ANY process reaches this one's hub."""
    import redis

    url = os.environ["REDIS_URL"]
    try:
        redis.Redis.from_url(url, socket_connect_timeout=1).ping()
    except redis.RedisError:
        pytest.skip("Redis is not reachable")

    async def scenario():
        relay = live.RedisRelay()
        q = live.hub.subscribe("org-r")
        try:
            relay.ensure_started()
            await asyncio.sleep(0.5)  # let it subscribe
            redis.Redis.from_url(url).publish(live.channel("org-r"), '{"type":"ping"}')
            assert await asyncio.wait_for(q.get(), timeout=5) == '{"type":"ping"}'
        finally:
            live.hub.unsubscribe("org-r", q)
            relay._task.cancel()

    asyncio.run(scenario())


# --- The SSE endpoint -------------------------------------------------------------------


@pytest.fixture
def fast_stream(monkeypatch):
    monkeypatch.setattr(live_router, "PING_SECONDS", 0.2)
    monkeypatch.setattr(live, "get_redis", lambda: None)  # deterministic: in-memory hub


def _events(lines, wanted: int):
    """Read `wanted` data events (skipping pings) from an open SSE response's lines."""
    out = []
    for line in lines:
        if line.startswith("data: "):
            out.append(json.loads(line[len("data: ") :]))
            if len(out) == wanted:
                return out
    return out


def test_stream_requires_login(make_client, alice, fast_stream):
    _, org_id = alice
    response = make_client().get(f"/api/v1/orgs/{org_id}/live")
    assert response.status_code == 401


def test_stream_refuses_other_tenants(alice, bob, fast_stream):
    _, alice_org = alice
    bob_client, _ = bob
    assert bob_client.get(f"/api/v1/orgs/{alice_org}/live").status_code == 404


def test_new_metrics_are_pushed_to_the_orgs_open_dashboard(alice, make_client, fast_stream):
    client, org_id = alice
    created = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"}).json()
    server_id, key = created["server"]["id"], created["agent_key"]
    agent = make_client()

    with client.stream("GET", f"/api/v1/orgs/{org_id}/live") as response:
        lines = response.iter_lines()
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        hello = _events(lines, 1)[0]
        assert hello["type"] == "hello" and hello["org_id"] == org_id

        batch = {"batch_id": "b-live-1", "points": [point(cpu_percent=87.5)]}
        assert (
            agent.post("/api/v1/ingest/metrics", json=batch, headers=agent_headers(key)).status_code
            == 202
        )

        event = _events(lines, 1)[0]
        assert event["type"] == "metrics"
        assert event["server_id"] == server_id
        assert event["server_name"] == "web-1"
        assert event["status"] == "online"
        assert event["point"]["cpu_percent"] == 87.5


def test_other_tenants_stream_never_sees_the_event(alice, bob, make_client, fast_stream):
    alice_client, alice_org = alice
    bob_client, bob_org = bob
    created = alice_client.post(f"/api/v1/orgs/{alice_org}/servers", json={"name": "a-1"}).json()
    agent = make_client()

    with bob_client.stream("GET", f"/api/v1/orgs/{bob_org}/live") as response:
        lines = response.iter_lines()
        assert _events(lines, 1)[0]["type"] == "hello"
        batch = {"batch_id": "b-live-2", "points": [point()]}
        agent.post(
            "/api/v1/ingest/metrics", json=batch, headers=agent_headers(created["agent_key"])
        )
        live.publish(bob_org, "marker", {})  # Bob's own event, sent AFTER Alice's metrics
        event = _events(lines, 1)[0]
        assert event["type"] == "marker"  # Alice's metrics event never reached Bob
        assert event["org_id"] == bob_org


def test_removed_member_stream_is_closed(alice, bob, fast_stream, monkeypatch):
    monkeypatch.setattr(live_router, "RECHECK_SECONDS", 0.0)
    alice_client, org_id = alice
    bob_client, _ = bob
    alice_client.post(
        f"/api/v1/orgs/{org_id}/members", json={"email": "bob@example.com", "role": "viewer"}
    )
    bob_id = bob_client.get("/api/v1/me").json()["id"]

    with bob_client.stream("GET", f"/api/v1/orgs/{org_id}/live") as response:
        lines = response.iter_lines()
        assert response.status_code == 200
        assert _events(lines, 1)[0]["type"] == "hello"
        alice_client.delete(f"/api/v1/orgs/{org_id}/members/{bob_id}")
        assert _events(lines, 1)[0]["type"] == "revoked"
