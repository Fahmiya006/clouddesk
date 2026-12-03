"""Registration, login, logout and refresh-token tests."""

from sqlalchemy import select

from app.core.database import SessionLocal
from app.modules.users.models import User

PASSWORD = "a-long-test-password"


def register(client, email="sam@example.com", password=PASSWORD, name="Sam"):
    return client.post(
        "/api/v1/auth/register", json={"full_name": name, "email": email, "password": password}
    )


def login(client, email="sam@example.com", password=PASSWORD):
    return client.post("/api/v1/auth/login", json={"email": email, "password": password})


def test_register_creates_user_and_personal_org(make_client):
    response = register(make_client())

    assert response.status_code == 201
    body = response.json()
    assert body["user"]["email"] == "sam@example.com"
    assert body["user"]["email_verified"] is False
    assert body["organization"]["slug"] == "sam-s-org"


def test_password_is_stored_hashed_with_argon2(make_client):
    register(make_client())

    with SessionLocal() as db:
        user = db.scalar(select(User))
    assert PASSWORD not in user.password_hash
    assert user.password_hash.startswith("$argon2")


def test_duplicate_email_is_rejected_case_insensitively(make_client):
    client = make_client()
    register(client)

    response = register(client, email="SAM@Example.com")

    assert response.status_code == 409
    assert response.json()["error"]["code"] == "conflict"


def test_short_password_fails_validation(make_client):
    response = register(make_client(), password="short")

    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "validation_error"
    assert error["details"][0]["field"] == "body.password"


def test_invalid_email_fails_validation(make_client):
    response = register(make_client(), email="not-an-email")

    assert response.status_code == 422


def test_login_sets_httponly_cookies_and_me_works(make_client):
    client = make_client()
    register(client)

    response = login(client)

    assert response.status_code == 200
    set_cookie = response.headers.get_list("set-cookie")
    assert any(c.startswith("access_token=") and "HttpOnly" in c for c in set_cookie)
    assert any(c.startswith("refresh_token=") and "HttpOnly" in c for c in set_cookie)
    me = client.get("/api/v1/me").json()
    assert me["email"] == "sam@example.com"
    assert me["organizations"][0]["role"] == "owner"


def test_wrong_password_and_unknown_email_give_the_same_error(make_client):
    client = make_client()
    register(client)

    wrong_password = login(client, password="wrong-password-123")
    unknown_email = login(client, email="nobody@example.com")

    assert wrong_password.status_code == unknown_email.status_code == 401
    assert wrong_password.json()["error"]["message"] == unknown_email.json()["error"]["message"]


def test_me_requires_login(make_client):
    response = make_client().get("/api/v1/me")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "unauthorized"


def test_logout_ends_the_session(make_client):
    client = make_client()
    register(client)
    login(client)

    assert client.post("/api/v1/auth/logout").status_code == 204
    assert client.get("/api/v1/me").status_code == 401
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_refresh_rotates_tokens(make_client):
    client = make_client()
    register(client)
    login(client)
    old_refresh = client.cookies.get("refresh_token")

    response = client.post("/api/v1/auth/refresh")

    assert response.status_code == 204
    assert client.cookies.get("refresh_token") != old_refresh
    assert client.get("/api/v1/me").status_code == 200


def test_reusing_an_old_refresh_token_revokes_the_session(make_client):
    client = make_client()
    register(client)
    login(client)
    stolen = client.cookies.get("refresh_token")
    client.post("/api/v1/auth/refresh")  # the real user refreshes; "stolen" is now used up

    attacker = make_client()
    attacker.cookies.set("refresh_token", stolen, path="/api/v1/auth")
    assert attacker.post("/api/v1/auth/refresh").status_code == 401

    # Reuse was detected, so the real user's current token was revoked too.
    assert client.post("/api/v1/auth/refresh").status_code == 401


def test_cross_site_post_is_blocked(make_client):
    response = make_client().post("/api/v1/auth/logout", headers={"Origin": "https://evil.example"})

    assert response.status_code == 403


def test_login_is_rate_limited_after_five_attempts(make_client):
    client = make_client()
    register(client)

    statuses = [login(client, password="wrong-password-123").status_code for _ in range(6)]

    assert statuses[:5] == [401] * 5
    assert statuses[5] == 429
    blocked = login(client)  # even the right password is refused while blocked
    assert blocked.status_code == 429
    assert int(blocked.headers["Retry-After"]) > 0
