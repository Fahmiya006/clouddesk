"""Rate-limit regression tests (from the security audit). Work with Redis or without
(REDIS_URL empty: in-memory counters).

conftest.py clears the rate-limit counters after every test.
"""


def test_password_spraying_many_emails_from_one_ip_is_limited(make_client):
    """API_DESIGN.md: 20/min per IP. Try 30 different emails from one IP."""
    c = make_client()
    codes = [
        c.post(
            "/api/v1/auth/login", json={"email": f"u{i}@example.com", "password": "Winter2026!"}
        ).status_code
        for i in range(30)
    ]
    assert 429 in codes, codes


def test_registration_is_rate_limited(make_client):
    """API_DESIGN.md: 5/hour per IP."""
    c = make_client()
    codes = [
        c.post(
            "/api/v1/auth/register",
            json={"full_name": "x", "email": f"r{i}@example.com", "password": "a-long-password"},
        ).status_code
        for i in range(8)
    ]
    assert 429 in codes, codes


def test_same_email_brute_force_is_limited(make_client):
    c = make_client()
    codes = [
        c.post(
            "/api/v1/auth/login", json={"email": "victim@example.com", "password": f"guess{i}"}
        ).status_code
        for i in range(7)
    ]
    assert 429 in codes, codes


def test_ingest_is_rate_limited_per_key(alice, make_client):
    from tests.test_servers import agent_headers

    client, org_id = alice
    key = client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "s"}).json()["agent_key"]
    agent = make_client()
    codes = [
        agent.post(
            "/api/v1/ingest/heartbeat", json={"hostname": "h"}, headers=agent_headers(key)
        ).status_code
        for _ in range(15)
    ]
    assert 429 in codes, codes
