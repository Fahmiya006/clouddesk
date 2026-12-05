"""Response cache, in-memory fallback store, rate-limit fallback and client IP.

The first half needs no database or Redis. The second half uses the real test
database (and whichever store REDIS_URL selects: Redis, or memory when empty).
"""

import uuid
from datetime import timedelta

import pytest
import redis
from pydantic import BaseModel
from starlette.requests import Request

from app.core import cache as cache_module
from app.core import rate_limit as rate_limit_module
from app.core import redis as redis_module
from app.core import request_context
from app.core.cache import cached, invalidate_org
from app.core.config import get_settings
from app.core.database import SessionLocal
from app.core.exceptions import TooManyRequestsError
from app.core.models import utcnow
from app.core.redis import MemoryStore, get_store
from app.modules.alerts import evaluator
from app.modules.ingest import dependencies as ingest_deps
from app.modules.servers.models import Server
from tests.test_servers import agent_headers, point

# --- In-memory store ------------------------------------------------------------------


class Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


@pytest.fixture
def clock(monkeypatch):
    c = Clock()
    monkeypatch.setattr(redis_module.time, "monotonic", c)
    return c


def test_memory_store_values_expire(clock):
    store = MemoryStore()
    store.set("a", "1", ttl_seconds=30)
    assert store.get("a") == "1"
    clock.now += 31
    assert store.get("a") is None


def test_memory_store_counts_hits_in_a_fixed_window(clock):
    store = MemoryStore()
    assert store.hit("k", 60) == (1, 60)
    clock.now += 20
    assert store.hit("k", 60) == (2, 40)  # same window: the end doesn't move
    clock.now += 41
    assert store.hit("k", 60) == (1, 60)  # window over: a fresh one starts


def test_memory_store_incr_and_delete_prefix():
    store = MemoryStore()
    assert store.incr("v", 100) == 1
    assert store.incr("v", 100) == 2
    store.set("rl:x", "1", 100)
    store.delete_prefix("rl:")
    assert store.get("rl:x") is None
    assert store.get("v") == "2"


def test_memory_store_never_grows_past_its_limit(clock):
    store = MemoryStore(max_keys=3)
    for i in range(5):
        store.set(f"k{i}", "x", 60)
    assert len(store._data) == 3
    assert store.get("k0") is None and store.get("k4") == "x"  # oldest dropped first


def test_empty_redis_url_selects_the_memory_store(monkeypatch):
    monkeypatch.setattr(redis_module, "get_redis", lambda: None)
    redis_module.get_store.cache_clear()
    try:
        assert redis_module.get_store() is redis_module.memory_store
    finally:
        redis_module.get_store.cache_clear()


# --- cached() -------------------------------------------------------------------------


class Answer(BaseModel):
    value: int


@pytest.fixture
def mem(monkeypatch):
    """Use a fresh in-memory store for cache unit tests."""
    store = MemoryStore()
    monkeypatch.setattr(cache_module, "get_store", lambda: store)
    return store


def test_cached_computes_once_then_serves_from_cache(mem):
    org, calls = uuid.uuid4(), []

    def compute():
        calls.append(1)
        return {"value": len(calls)}

    first = cached(org, "x", {"a": 1}, Answer, compute, ttl_seconds=30)
    second = cached(org, "x", {"a": 1}, Answer, compute, ttl_seconds=30)
    assert first == second == Answer(value=1)
    assert len(calls) == 1


def test_different_params_and_orgs_are_cached_separately(mem):
    org = uuid.uuid4()
    assert cached(org, "x", {"a": 1}, Answer, lambda: {"value": 1}, 30).value == 1
    assert cached(org, "x", {"a": 2}, Answer, lambda: {"value": 2}, 30).value == 2
    assert cached(uuid.uuid4(), "x", {"a": 1}, Answer, lambda: {"value": 3}, 30).value == 3


def test_invalidate_org_forces_a_fresh_answer(mem):
    org, other = uuid.uuid4(), uuid.uuid4()
    cached(org, "x", {}, Answer, lambda: {"value": 1}, 30)
    cached(other, "x", {}, Answer, lambda: {"value": 1}, 30)

    invalidate_org(org)

    assert cached(org, "x", {}, Answer, lambda: {"value": 2}, 30).value == 2
    assert cached(other, "x", {}, Answer, lambda: {"value": 2}, 30).value == 1  # untouched


def test_ttl_zero_turns_caching_off(mem):
    org = uuid.uuid4()
    cached(org, "x", {}, Answer, lambda: {"value": 1}, 0)
    assert cached(org, "x", {}, Answer, lambda: {"value": 2}, 0).value == 2
    assert mem._data == {}


class BrokenStore:
    """A configured Redis that is down."""

    def __getattr__(self, name):
        def fail(*args, **kwargs):
            raise redis.ConnectionError("down")

        return fail


def test_cache_errors_never_break_the_request(monkeypatch):
    monkeypatch.setattr(cache_module, "get_store", lambda: BrokenStore())
    assert cached(uuid.uuid4(), "x", {}, Answer, lambda: {"value": 7}, 30).value == 7
    invalidate_org(uuid.uuid4())  # logs a warning, doesn't raise


# --- Rate limiting --------------------------------------------------------------------


def test_rate_limit_without_redis_still_blocks(monkeypatch):
    store = MemoryStore()
    monkeypatch.setattr(rate_limit_module, "get_store", lambda: store)
    for _ in range(3):
        rate_limit_module.enforce_rate_limit("rl:test:a", limit=3, window_seconds=60)
    with pytest.raises(TooManyRequestsError) as exc:
        rate_limit_module.enforce_rate_limit("rl:test:a", limit=3, window_seconds=60)
    assert int(exc.value.headers["Retry-After"]) >= 1


def test_rate_limit_falls_back_to_memory_when_redis_is_down(monkeypatch):
    """Previously the limiter let everything through when Redis failed."""
    monkeypatch.setattr(rate_limit_module, "get_store", lambda: BrokenStore())
    monkeypatch.setattr(rate_limit_module, "memory_store", MemoryStore())
    for _ in range(2):
        rate_limit_module.enforce_rate_limit("rl:test:b", limit=2, window_seconds=60)
    with pytest.raises(TooManyRequestsError):
        rate_limit_module.enforce_rate_limit("rl:test:b", limit=2, window_seconds=60)


# --- Client IP --------------------------------------------------------------------------


def make_request(headers: dict, client=("10.0.0.5", 1234)) -> Request:
    raw = [(k.lower().encode(), v.encode()) for k, v in headers.items()]
    return Request({"type": "http", "headers": raw, "client": client})


def test_client_ip_is_the_connection_address_by_default():
    request = make_request({"True-Client-IP": "1.2.3.4"})
    assert request_context.resolve_client_ip(request) == "10.0.0.5"


def test_client_ip_header_is_used_when_configured(monkeypatch):
    monkeypatch.setattr(get_settings(), "client_ip_header", "True-Client-IP")
    assert request_context.resolve_client_ip(make_request({"True-Client-IP": "1.2.3.4"})) == (
        "1.2.3.4"
    )
    # Missing or garbage values fall back to the connection address.
    assert request_context.resolve_client_ip(make_request({})) == "10.0.0.5"
    bad = make_request({"True-Client-IP": "not-an-ip"})
    assert request_context.resolve_client_ip(bad) == "10.0.0.5"


# --- Health -----------------------------------------------------------------------------


def test_ready_reports_redis_disabled_without_redis_url(client, monkeypatch):
    from app.modules.health import service

    monkeypatch.setattr(service, "is_redis_configured", lambda: False)
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "redis": "disabled"}


# --- Endpoints (real database) ----------------------------------------------------------


def nonzero(counts: dict) -> dict:
    return {k: v for k, v in counts.items() if v}


def _set_status_behind_the_apis_back(server_id: str, status: str) -> None:
    with SessionLocal() as db:
        db.get(Server, uuid.UUID(server_id)).status = status
        db.commit()


@pytest.fixture
def server(alice):
    client, org_id = alice
    body = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"}).json()
    return body["server"]["id"], body["agent_key"]


def test_overview_is_cached_until_the_org_is_invalidated(alice, server):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/overview"
    assert nonzero(client.get(url).json()["servers"]) == {"pending": 1}

    _set_status_behind_the_apis_back(server[0], "offline")
    assert nonzero(client.get(url).json()["servers"]) == {"pending": 1}  # served from cache

    invalidate_org(org_id)
    assert nonzero(client.get(url).json()["servers"]) == {"offline": 1}


def test_changes_made_through_the_api_clear_the_cache(alice, server):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/servers"
    assert [s["name"] for s in client.get(url).json()["items"]] == ["web-1"]

    client.post(url, json={"name": "web-2"})

    assert [s["name"] for s in client.get(url).json()["items"]] == ["web-1", "web-2"]


def test_new_agent_data_clears_the_cache(alice, server, make_client):
    client, org_id = alice
    server_id, key = server
    url = f"/api/v1/orgs/{org_id}/servers"
    assert client.get(url).json()["items"][0]["status"] == "pending"

    agent = make_client()
    response = agent.post(
        "/api/v1/ingest/metrics",
        json={"batch_id": str(uuid.uuid4()), "points": [point()]},
        headers=agent_headers(key),
    )
    assert response.status_code == 202

    assert client.get(url).json()["items"][0]["status"] == "online"
    overview = client.get(f"/api/v1/orgs/{org_id}/overview").json()
    assert nonzero(overview["servers"]) == {"online": 1}


def test_background_jobs_clear_the_cache(alice, server):
    """Alerts and status changes from Celery (no HTTP request) invalidate too."""
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/overview"
    with SessionLocal() as db:
        row = db.get(Server, uuid.UUID(server[0]))
        row.status, row.last_seen_at = "online", utcnow() - timedelta(minutes=10)
        db.commit()
    invalidate_org(org_id)
    assert nonzero(client.get(url).json()["servers"]) == {"online": 1}

    with SessionLocal() as db:
        assert evaluator.mark_offline_servers(db) == 1

    assert nonzero(client.get(url).json()["servers"]) == {"offline": 1}


def test_cached_answers_are_never_shared_between_orgs(alice, bob, server):
    client, org_id = alice
    bob_client, bob_org = bob
    assert nonzero(client.get(f"/api/v1/orgs/{org_id}/overview").json()["servers"]) == {
        "pending": 1
    }
    assert nonzero(bob_client.get(f"/api/v1/orgs/{bob_org}/overview").json()["servers"]) == {}
    # Bob still can't read Alice's (cached) overview.
    assert bob_client.get(f"/api/v1/orgs/{org_id}/overview").status_code in (403, 404)


def test_metrics_chart_and_reports_are_cached(alice, server):
    client, org_id = alice
    server_id = server[0]
    chart = f"/api/v1/orgs/{org_id}/servers/{server_id}/metrics?range=1h"
    assert client.get(chart).status_code == 200
    assert client.get(f"/api/v1/orgs/{org_id}/reports/uptime").status_code == 200

    keys = [k for k in _all_cache_keys() if f"cache:{org_id}:" in k]
    assert any(":server_metrics:" in k for k in keys)
    assert any(":report_uptime:" in k for k in keys)


def test_csv_exports_are_not_cached(alice, server):
    client, org_id = alice
    response = client.get(f"/api/v1/orgs/{org_id}/reports/uptime?format=csv")
    assert response.status_code == 200
    assert not [k for k in _all_cache_keys() if ":report_uptime:" in k]


def _all_cache_keys() -> list[str]:
    store = get_store()
    if isinstance(store, MemoryStore):
        return list(store._data)
    return list(store.client.scan_iter("cache:*"))


# --- Ingest per-IP limit -------------------------------------------------------------


def test_ingest_is_rate_limited_per_ip_even_with_fake_keys(make_client, monkeypatch):
    monkeypatch.setattr(ingest_deps, "INGEST_PER_IP_PER_MINUTE", 5)
    agent = make_client()
    codes = [
        agent.post(
            "/api/v1/ingest/heartbeat",
            json={"hostname": "h"},
            headers=agent_headers("cd_agent_fake"),
        ).status_code
        for _ in range(8)
    ]
    assert codes[:5] == [401] * 5
    assert 429 in codes[5:]
