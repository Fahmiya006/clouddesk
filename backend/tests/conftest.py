"""Shared test setup.

Tests must not depend on your personal .env file, so we set safe, fake
environment variables BEFORE the app is imported. pytest loads conftest.py
first, which makes this the right place.
"""

import os

os.environ.update(
    {
        "ENVIRONMENT": "test",
        "LOG_LEVEL": "WARNING",
        "POSTGRES_USER": "test_user",
        "POSTGRES_PASSWORD": "test_password",
        "POSTGRES_DB": "test_db",
        "POSTGRES_HOST": "localhost",
        "POSTGRES_PORT": "5432",
    }
)

import pytest  # noqa: E402  (must come after setting env vars)
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.core.database import get_db  # noqa: E402
from app.main import create_app  # noqa: E402


class FakeSession:
    """Stands in for a real database session so unit tests need no database."""

    def __init__(self, healthy: bool = True):
        self.healthy = healthy

    def execute(self, *args, **kwargs):
        if not self.healthy:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.fixture
def app() -> FastAPI:
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """A client whose database is healthy."""
    app.dependency_overrides[get_db] = lambda: FakeSession(healthy=True)
    # raise_server_exceptions=False lets us test our 500 error handler.
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client_db_down(app: FastAPI) -> TestClient:
    """A client whose database is unreachable."""
    app.dependency_overrides[get_db] = lambda: FakeSession(healthy=False)
    return TestClient(app, raise_server_exceptions=False)
