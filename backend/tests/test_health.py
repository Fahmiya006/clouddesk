"""Tests for the health endpoints."""


def test_live_returns_ok(client):
    response = client.get("/api/v1/health/live")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready_returns_ok_when_database_is_reachable(client):
    response = client.get("/api/v1/health/ready")

    assert response.status_code == 200
    assert response.json() == {"status": "ok", "database": "ok", "redis": "ok"}


def test_ready_returns_503_when_database_is_down(client_db_down):
    response = client_db_down.get("/api/v1/health/ready")

    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "service_unavailable"
    assert error["message"] == "Database is not reachable."


def test_ready_returns_503_when_redis_is_down(app, client, monkeypatch):
    from app.modules.health import service

    monkeypatch.setattr(service, "is_redis_reachable", lambda: False)

    response = client.get("/api/v1/health/ready")

    assert response.status_code == 503
    assert response.json()["error"]["message"] == "Redis is not reachable."
