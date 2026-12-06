"""Shared test setup.

- Health/error tests use a FAKE database session, so they run anywhere.
- Feature tests (auth, orgs, servers, monitors) use a REAL PostgreSQL database
  called "clouddesk_test". It is created automatically and wiped between tests,
  so your development data is never touched.

Start PostgreSQL first:  brew services start postgresql@17  (or ./start-clouddesk.sh)
"""

import os

# Settings must be in place BEFORE the app is imported. Real environment variables
# win over .env, so these override your .env only for the test run.
os.environ["ENVIRONMENT"] = "test"
os.environ["POSTGRES_DB"] = "clouddesk_test"  # never the development database
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-not-for-real-use-123456")

import pytest  # noqa: E402
from fastapi import FastAPI  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.exc import DBAPIError, OperationalError  # noqa: E402

import app.models  # noqa: E402, F401  (registers all tables)
from app.core.config import get_settings  # noqa: E402
from app.core.database import Base, engine, get_db  # noqa: E402
from app.core.rate_limit import reset_rate_limits  # noqa: E402
from app.core.redis import get_store, memory_store  # noqa: E402
from app.main import create_app  # noqa: E402
from app.modules.health import service as health_service  # noqa: E402
from app.modules.monitors import url_safety  # noqa: E402

# --- Fake DNS: tests never depend on the real internet ------------------------------

FAKE_DNS = {
    "localtest.me": ["127.0.0.1"],  # a real public name that points to localhost
    "rebind.example.com": ["127.0.0.1"],
}


@pytest.fixture(autouse=True)
def fake_dns(monkeypatch):
    """Monitor URLs are checked against DNS when saved. Unknown names act like
    'no internet', which the app allows (the checker re-checks before each request)."""

    def resolve(host: str, port: int) -> list[str]:
        if host in FAKE_DNS:
            return FAKE_DNS[host]
        raise OSError("name not known (fake DNS)")

    monkeypatch.setattr(url_safety, "resolve_host", resolve)


# --- Fake database (for health tests) --------------------------------------------


class FakeSession:
    """Stands in for a real database session so unit tests need no database."""

    def __init__(self, healthy: bool = True):
        self.healthy = healthy

    def execute(self, *args, **kwargs):
        if not self.healthy:
            raise OperationalError("SELECT 1", {}, Exception("connection refused"))


@pytest.fixture
def app(monkeypatch) -> FastAPI:
    # Health tests shouldn't need a real Redis either.
    monkeypatch.setattr(health_service, "is_redis_configured", lambda: True)
    monkeypatch.setattr(health_service, "is_redis_reachable", lambda: True)
    return create_app()


@pytest.fixture
def client(app: FastAPI) -> TestClient:
    """A client whose (fake) database is healthy."""
    app.dependency_overrides[get_db] = lambda: FakeSession(healthy=True)
    # raise_server_exceptions=False lets us test our 500 error handler.
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture
def client_db_down(app: FastAPI) -> TestClient:
    """A client whose (fake) database is unreachable."""
    app.dependency_overrides[get_db] = lambda: FakeSession(healthy=False)
    return TestClient(app, raise_server_exceptions=False)


# --- Real test database ------------------------------------------------------------


def _create_test_database() -> None:
    """Create the clouddesk_test database if it doesn't exist yet."""
    admin_url = get_settings().database_url.set(database="postgres")
    admin_engine = create_engine(admin_url, isolation_level="AUTOCOMMIT")
    with admin_engine.connect() as conn:
        exists = conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = 'clouddesk_test'"))
        if not exists:
            conn.execute(text("CREATE DATABASE clouddesk_test"))
    admin_engine.dispose()


@pytest.fixture(scope="session")
def database():
    """Build all tables once per test run."""
    try:
        _create_test_database()
    except DBAPIError as exc:
        pytest.fail(
            "Can't set up the PostgreSQL test database. "
            "Start it with 'brew services start postgresql@17' and check .env.\n"
            f"Details: {exc.orig}",
            pytrace=False,
        )
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()


@pytest.fixture
def db_app(database) -> FastAPI:
    application = create_app()
    yield application
    # Empty every table after each test, so tests never affect each other.
    with engine.begin() as conn:
        tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
        conn.execute(text(f"TRUNCATE {tables} RESTART IDENTITY CASCADE"))
    # Reset rate-limit counters and cached answers so tests don't affect each other.
    reset_rate_limits()
    memory_store.clear()
    try:
        get_store().delete_prefix("cache:")
    except Exception:  # Redis configured but not running: nothing to clear there
        pass


@pytest.fixture
def make_client(db_app: FastAPI):
    """Factory: each call returns a new client with its own cookie jar (= a new browser)."""

    def _make() -> TestClient:
        return TestClient(db_app)

    return _make


def register_and_login(client: TestClient, email: str, name: str = "Test User") -> str:
    """Create an account, log in, and return the id of the user's personal org."""
    password = "a-long-test-password"
    response = client.post(
        "/api/v1/auth/register", json={"full_name": name, "email": email, "password": password}
    )
    assert response.status_code == 201, response.text
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return client.get("/api/v1/me").json()["organizations"][0]["id"]


@pytest.fixture
def alice(make_client):
    """Logged-in user 'Alice' with her own org. Returns (client, org_id)."""
    client = make_client()
    return client, register_and_login(client, "alice@example.com", "Alice")


@pytest.fixture
def bob(make_client):
    """A second, unrelated user 'Bob' with his own org. Returns (client, org_id)."""
    client = make_client()
    return client, register_and_login(client, "bob@example.com", "Bob")
