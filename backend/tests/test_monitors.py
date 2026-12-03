"""Application (website/API) monitor registration, validation and isolation."""

import pytest

from app.modules.monitors.url_safety import validate_monitor_url


def monitor_body(**overrides):
    data = {"name": "Homepage", "url": "https://example.com", "interval_seconds": 60}
    return data | overrides


def create(client, org_id, **overrides):
    return client.post(f"/api/v1/orgs/{org_id}/monitors", json=monitor_body(**overrides))


def test_create_monitor_with_defaults(alice):
    client, org_id = alice

    response = create(client, org_id, expected_status_codes=[200, 301])

    assert response.status_code == 201
    body = response.json()
    assert body["current_status"] == "pending"
    assert body["method"] == "GET"
    assert body["timeout_seconds"] == 10
    assert body["expected_status_codes"] == [200, 301]


@pytest.mark.parametrize(
    "url",
    [
        "http://localhost/admin",
        "http://127.0.0.1:8080",
        "http://10.0.0.5",
        "http://192.168.1.1",
        "http://169.254.169.254/latest/meta-data/",  # cloud metadata service
        "http://[::1]/",
        "http://db.internal",
        "http://intranet",
        "ftp://example.com",
        "https://user:pass@example.com",
        "https://example.com:5432",
        "not a url",
    ],
)
def test_unsafe_urls_are_rejected(url):
    with pytest.raises(ValueError):
        validate_monitor_url(url)


def test_unsafe_url_returns_422_from_api(alice):
    client, org_id = alice

    response = create(client, org_id, url="http://169.254.169.254/")

    assert response.status_code == 422
    assert response.json()["error"]["details"][0]["field"] == "body.url"


@pytest.mark.parametrize(
    "overrides",
    [
        {"interval_seconds": 45},
        {"timeout_seconds": 0},
        {"method": "DELETE"},
        {"expected_status_codes": [999]},
        {"name": ""},
        {"request_headers": {"Host": "evil.example"}},
    ],
)
def test_invalid_monitor_fields_are_rejected(alice, overrides):
    client, org_id = alice

    assert create(client, org_id, **overrides).status_code == 422


def test_update_pause_resume_and_delete(alice):
    client, org_id = alice
    monitor_id = create(client, org_id).json()["id"]
    url = f"/api/v1/orgs/{org_id}/monitors/{monitor_id}"

    updated = client.patch(url, json={"name": "Main site", "interval_seconds": 300})
    assert updated.json()["name"] == "Main site"
    assert updated.json()["interval_seconds"] == 300

    paused = client.post(f"{url}/pause").json()
    assert paused["is_active"] is False
    assert paused["current_status"] == "paused"

    resumed = client.post(f"{url}/resume").json()
    assert resumed["is_active"] is True
    assert resumed["current_status"] == "pending"

    assert client.delete(url).status_code == 204
    assert client.get(url).status_code == 404


def test_list_filters_by_status_and_search(alice):
    client, org_id = alice
    create(client, org_id, name="Homepage", url="https://example.com")
    api_id = create(client, org_id, name="Public API", url="https://api.example.org").json()["id"]
    client.post(f"/api/v1/orgs/{org_id}/monitors/{api_id}/pause")

    paused = client.get(f"/api/v1/orgs/{org_id}/monitors?status=paused").json()["items"]
    search = client.get(f"/api/v1/orgs/{org_id}/monitors?q=homepage").json()["items"]

    assert [m["name"] for m in paused] == ["Public API"]
    assert [m["name"] for m in search] == ["Homepage"]


def test_other_org_cannot_see_or_change_monitor(alice, bob):
    alice_client, alice_org = alice
    bob_client, bob_org = bob
    monitor_id = create(alice_client, alice_org).json()["id"]

    for org in (alice_org, bob_org):
        url = f"/api/v1/orgs/{org}/monitors/{monitor_id}"
        assert bob_client.get(url).status_code == 404
        assert bob_client.patch(url, json={"name": "x"}).status_code == 404
        assert bob_client.delete(url).status_code == 404
        assert bob_client.post(f"{url}/pause").status_code == 404


def test_headers_are_masked_and_mask_round_trip_keeps_secret(alice):
    from app.core.database import SessionLocal
    from app.modules.monitors.models import Monitor

    client, org_id = alice
    created = create(client, org_id, request_headers={"Authorization": "Bearer X"}).json()
    assert created["request_headers"] == {"Authorization": "********"}

    url = f"/api/v1/orgs/{org_id}/monitors/{created['id']}"
    patched = client.patch(
        url, json={"request_headers": {"Authorization": "********", "X-New": "1"}}
    )

    assert patched.status_code == 200
    with SessionLocal() as db:
        stored = db.get(Monitor, created["id"]).request_headers
    assert stored == {"Authorization": "Bearer X", "X-New": "1"}
