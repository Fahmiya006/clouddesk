"""Security audit regression tests (copied from the security audit thread).

Each test asserts the SECURE behaviour; a failing test means a weakness is back.
"""

import pytest

from app.modules.monitors.url_safety import validate_monitor_url
from tests.conftest import register_and_login
from tests.test_orgs import add_member
from tests.test_servers import agent_headers, point, server  # noqa: F401


@pytest.fixture
def alice_with_viewer(make_client, alice):
    alice_client, org_id = alice
    dave = make_client()
    register_and_login(dave, "dave@example.com", "Dave")
    assert add_member(alice_client, org_id, "dave@example.com", "viewer").status_code == 201
    return alice_client, dave, org_id


# ---------- Sensitive data exposure ----------


def test_viewer_cannot_read_monitor_secret_headers(alice_with_viewer):
    alice, dave, org_id = alice_with_viewer
    r = alice.post(
        f"/api/v1/orgs/{org_id}/monitors",
        json={
            "name": "API",
            "url": "https://api.example.com/health",
            "request_headers": {"Authorization": "Bearer SUPER-SECRET-TOKEN"},
        },
    )
    assert r.status_code == 201
    body = dave.get(f"/api/v1/orgs/{org_id}/monitors/{r.json()['id']}").text
    assert "SUPER-SECRET-TOKEN" not in body


# ---------- Input validation ----------


def test_patch_cannot_set_forbidden_host_header(alice):
    client, org_id = alice
    r = client.post(
        f"/api/v1/orgs/{org_id}/monitors",
        json={"name": "Site", "url": "https://example.com"},
    )
    mid = r.json()["id"]
    r = client.patch(
        f"/api/v1/orgs/{org_id}/monitors/{mid}",
        json={"request_headers": {"Host": "internal-admin.svc"}},
    )
    assert r.status_code == 422, r.text


def test_header_names_with_newlines_are_rejected(alice):
    client, org_id = alice
    r = client.post(
        f"/api/v1/orgs/{org_id}/monitors",
        json={
            "name": "Site",
            "url": "https://example.com",
            "request_headers": {"X-A\r\nX-Injected": "1"},
        },
    )
    assert r.status_code == 422, r.text


# ---------- SSRF (save-time URL check) ----------


@pytest.mark.parametrize(
    "url",
    [
        "http://127.1/",  # short form of 127.0.0.1
        "http://0177.0.0.1/",  # octal 127.0.0.1
        "http://0x7f.0.0.1/",  # hex 127.0.0.1
        "http://[::ffff:127.0.0.1]/",  # IPv4-mapped IPv6 loopback
        "http://[::ffff:169.254.169.254]/",  # mapped cloud metadata
        "http://localtest.me/",  # public DNS name that resolves to 127.0.0.1
    ],
)
def test_ssrf_bypass_urls_are_rejected(url):
    with pytest.raises(ValueError):
        validate_monitor_url(url)


# ---------- Org isolation / lifecycle ----------


def test_deleted_org_agent_key_stops_working(alice, make_client):
    client, org_id = alice
    r = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"})
    key = r.json()["agent_key"]
    assert client.delete(f"/api/v1/orgs/{org_id}").status_code == 204
    agent = make_client()
    r = agent.post(
        "/api/v1/ingest/metrics",
        json={"batch_id": "after-delete", "points": [point()]},
        headers=agent_headers(key),
    )
    assert r.status_code == 401, r.status_code


def test_search_query_is_not_sql_injectable(alice, bob):
    a, a_org = alice
    b, b_org = bob
    b.post(f"/api/v1/orgs/{b_org}/monitors", json={"name": "Bob", "url": "https://bob.example"})
    for q in ["' OR 1=1 --", "%", "%' OR org_id IS NOT NULL --"]:
        r = a.get(f"/api/v1/orgs/{a_org}/monitors", params={"q": q})
        assert r.status_code == 200
        assert r.json()["items"] == []


def test_viewer_cannot_rotate_or_delete(alice_with_viewer):
    alice, dave, org_id = alice_with_viewer
    sid = alice.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "s"}).json()["server"]["id"]
    assert dave.post(f"/api/v1/orgs/{org_id}/servers/{sid}/rotate-key").status_code == 403
    assert dave.delete(f"/api/v1/orgs/{org_id}/servers/{sid}").status_code == 403
    assert dave.delete(f"/api/v1/orgs/{org_id}").status_code == 403
    me = dave.get("/api/v1/me").json()["id"]
    assert (
        dave.patch(f"/api/v1/orgs/{org_id}/members/{me}", json={"role": "owner"}).status_code == 403
    )


# ---------- API hardening ----------


def test_ingest_rejects_oversized_chunked_body(server, make_client):  # noqa: F811
    _, key = server
    agent = make_client()
    big = b'{"batch_id":"x","points":[' + b'{"recorded_at":"2026-01-01T00:00:00Z"},' * 5000
    big = big.rstrip(b",") + b"]}"

    def gen():
        yield big  # a generator body is sent chunked, with no Content-Length header

    r = agent.post(
        "/api/v1/ingest/metrics",
        content=gen(),
        headers={**agent_headers(key), "Content-Type": "application/json"},
    )
    assert len(big) > 64 * 1024
    assert r.status_code == 413, r.status_code


def test_security_headers_present(make_client):
    r = make_client().get("/api/v1/health/live")
    for h in ("X-Content-Type-Options", "X-Frame-Options", "Strict-Transport-Security"):
        assert h in r.headers, f"missing {h}"


def test_cross_site_logout_blocked(make_client):
    r = make_client().post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"})
    assert r.status_code == 403


# ---------- Secret management ----------


def test_production_rejects_weak_jwt_secret(monkeypatch):
    from pydantic import ValidationError

    from app.core.config import Settings

    with pytest.raises(ValidationError):
        Settings(
            environment="production",
            jwt_secret_key="change-me-to-a-long-random-string",
            postgres_user="u",
            postgres_password="p",
            postgres_db="d",
        )
