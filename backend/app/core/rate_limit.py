"""Simple fixed-window rate limiting with Redis.

Each key (e.g. "rl:login:1.2.3.4:sam@x.com") gets a counter that expires after
the window. If the counter goes above the limit, the request is refused.
"""

import logging

import redis

from app.core.exceptions import TooManyRequestsError
from app.core.redis import get_redis

logger = logging.getLogger(__name__)


def enforce_rate_limit(key: str, limit: int, window_seconds: int) -> None:
    try:
        r = get_redis()
        pipe = r.pipeline()
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)  # start the window on the first hit
        count, _ = pipe.execute()
        ttl = r.ttl(key)
    except redis.RedisError:
        # If Redis is down we let the request through ("fail open") rather than
        # locking everyone out, and log it so we notice.
        logger.warning("Rate limiter unavailable (Redis error); allowing request")
        return

    if count > limit:
        retry_after = max(ttl, 1)
        raise TooManyRequestsError(
            f"Too many attempts. Try again in {retry_after} seconds.",
            headers={"Retry-After": str(retry_after)},
        )
