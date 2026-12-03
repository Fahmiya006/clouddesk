"""Database connection setup (SQLAlchemy 2.0).

- engine:       manages a pool of connections to PostgreSQL
- SessionLocal: a factory that creates sessions (one "conversation" with the DB)
- Base:         parent class for all future database models (tables)
- get_db:       FastAPI dependency that gives each request its own session
"""

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from app.core.config import get_settings

engine = create_engine(
    get_settings().database_url,
    pool_pre_ping=True,  # test a connection before using it (avoids stale ones)
)

SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """All models inherit from this, so Alembic can discover their tables."""


def get_db() -> Iterator[Session]:
    """Open a session for one request and always close it afterwards."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
