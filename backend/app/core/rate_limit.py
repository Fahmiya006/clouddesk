"""Simple fixed-window rate limiting (Redis, or in-memory when REDIS_URL is empty).

Each key (e.g. "rl:login:1.2.3.4:sam@x.com") gets a counter that expires after
the window. If the counter goes above the limit, the request is refused.
"""

import logging

import redis

from app.core.exceptions import TooManyRequestsError
from app.core.redis import get_store, memory_store

logger = logging.getLogger(__name__)


def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    try:
        count, ttl = get_store().hit(key, window_seconds)
    except redis.RedisError:
        # Redis is configured but unreachable: keep protecting this process with
        # its own in-memory counters rather than letting everything through.
        logger.warning("Rate limiter: Redis unavailable, using in-memory counters")
        count, ttl = memory_store.hit(key, window_seconds)

    if count > limit:
        retry_after = max(ttl, 1)
        raise TooManyRequestsError(
            f"Too many attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )


def reset_rate_limits() -> None:
    """Clear every rate-limit counter (used by the tests)."""
    memory_store.delete_prefix("rl:")
    try:
        get_store().delete_prefix("rl:")
    except redis.RedisError:
        pass
