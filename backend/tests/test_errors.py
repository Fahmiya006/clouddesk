"""Tests for error handling, request IDs and configuration."""

from app.core.config import Settings


def test_every_response_has_a_request_id(client):
    response = client.get("/api/v1/health/live")

    assert response.headers["X-Request-ID"].startswith("req_")


def test_unknown_url_returns_standard_error_shape(client):
    response = client.get("/api/v1/does-not-exist")

    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_unexpected_error_returns_500_without_leaking_details(app, client):
    @app.get("/boom")
    def boom():
        raise RuntimeError("secret internal detail")

    response = client.get("/boom")

    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "internal_error"
    assert "secret internal detail" not in response.text


def test_database_password_is_hidden_when_printed():
    settings = Settings()

    assert "test_password" not in repr(settings)
    assert settings.database_url.drivername == "postgresql+psycopg"
