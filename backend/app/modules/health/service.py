"""Health-check logic, kept separate from HTTP so it can be reused and tested."""

import logging

import redis
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.redis import get_redis

logger = logging.getLogger(__name__)


def is_database_reachable(db: Session) -> bool:
    """Run the simplest possible query. True if PostgreSQL answers."""
    try:
        db.execute(text("SELECT 1"))
        return True
    except SQLAlchemyError:
        logger.exception("Database health check failed")
        return False


def is_redis_configured() -> bool:
    """False when REDIS_URL is empty (the app then uses its in-memory fallback)."""
    return get_redis() is not None


def is_redis_reachable() -> bool:
    try:
        client = get_redis()
        return client is not None and bool(client.ping())
    except redis.RedisError:
        logger.exception("Redis health check failed")
        return False
