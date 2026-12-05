"""Shared Redis connection, and a key-value store that works with or without Redis.

REDIS_URL is optional:
- Set (local Redis, Docker, or a free Upstash "rediss://..." URL): caching and rate
  limits are shared by every API worker and every server.
- Empty: everything falls back to a small in-memory store inside each process. Fine
  for local development; with several workers each one keeps its own counters/cache.

Callers use get_store() and never need to know which one they got.
"""

import logging
import threading
import time
from functools import lru_cache
from typing import Protocol

import redis

from app.core.config import get_settings

logger = logging.getLogger(__name__)


@lru_cache
def get_redis() -> redis.Redis | None:
    """The Redis client, or None when REDIS_URL is empty (in-memory mode)."""
    url = get_settings().redis_url.strip()
    if not url:
        return None
    # rediss:// (TLS, used by Upstash) works out of the box with redis-py.
    return redis.Redis.from_url(
        url,
        decode_responses=True,
        socket_timeout=2,
        socket_connect_timeout=2,
        health_check_interval=30,  # managed Redis closes idle connections; re-check them
    )


class KeyValueStore(Protocol):
    def get(self, key: str) -> str | None: ...
    def set(self, key: str, value: str, ttl_seconds: int) -> None: ...
    def incr(self, key: str, ttl_seconds: int) -> int: ...
    def hit(self, key: str, window_seconds: int) -> tuple[int, int]: ...
    def delete_prefix(self, prefix: str) -> None: ...


class RedisStore:
    """KeyValueStore backed by Redis. Errors (redis.RedisError) reach the caller."""

    def __init__(self, client: redis.Redis):
        self.client = client

    def get(self, key: str) -> str | None:
        return self.client.get(key)

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        self.client.set(key, value, ex=ttl_seconds)

    def incr(self, key: str, ttl_seconds: int) -> int:
        pipe = self.client.pipeline()
        pipe.incr(key)
        pipe.expire(key, ttl_seconds)
        value, _ = pipe.execute()
        return int(value)

    def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        """Count one hit in a fixed window. Returns (hits so far, seconds left in window)."""
        pipe = self.client.pipeline()  # one round trip (matters on a remote Upstash)
        pipe.incr(key)
        pipe.expire(key, window_seconds, nx=True)  # start the window on the first hit
        pipe.ttl(key)
        count, _, ttl = pipe.execute()
        return int(count), int(ttl)

    def delete_prefix(self, prefix: str) -> None:
        keys = list(self.client.scan_iter(f"{prefix}*"))
        if keys:
            self.client.delete(*keys)


class MemoryStore:
    """KeyValueStore kept in this process's memory. Thread-safe, size-bounded."""

    def __init__(self, max_keys: int = 10_000):
        self.max_keys = max_keys
        self._data: dict[str, tuple[str, float]] = {}  # key -> (value, expires at)
        self._lock = threading.Lock()

    def _alive(self, key: str, now: float) -> tuple[str, float] | None:
        item = self._data.get(key)
        if item is not None and item[1] <= now:
            del self._data[key]
            return None
        return item

    def _put(self, key: str, value: str, expires_at: float, now: float) -> None:
        if key not in self._data and len(self._data) >= self.max_keys:
            for k in [k for k, (_, exp) in self._data.items() if exp <= now]:
                del self._data[k]
            while len(self._data) >= self.max_keys:  # still full: drop the oldest
                del self._data[next(iter(self._data))]
        self._data[key] = (value, expires_at)

    def get(self, key: str) -> str | None:
        with self._lock:
            item = self._alive(key, time.monotonic())
            return item[0] if item else None

    def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._lock:
            now = time.monotonic()
            self._data.pop(key, None)  # re-insert so it counts as newest
            self._put(key, value, now + ttl_seconds, now)

    def incr(self, key: str, ttl_seconds: int) -> int:
        with self._lock:
            now = time.monotonic()
            item = self._alive(key, now)
            value = int(item[0]) + 1 if item else 1
            self._put(key, str(value), now + ttl_seconds, now)
            return value

    def hit(self, key: str, window_seconds: int) -> tuple[int, int]:
        with self._lock:
            now = time.monotonic()
            item = self._alive(key, now)
            if item is None:
                count, expires_at = 1, now + window_seconds
            else:
                count, expires_at = int(item[0]) + 1, item[1]
            self._put(key, str(count), expires_at, now)
            return count, max(int(expires_at - now + 0.999), 1)

    def delete_prefix(self, prefix: str) -> None:
        with self._lock:
            for key in [k for k in self._data if k.startswith(prefix)]:
                del self._data[key]

    def clear(self) -> None:
        with self._lock:
            self._data.clear()


# One per process. Also used as the emergency fallback when Redis is unreachable.
memory_store = MemoryStore()


@lru_cache
def get_store() -> KeyValueStore:
    client = get_redis()
    if client is None:
        logger.info("REDIS_URL is empty: using the in-memory cache and rate limiter")
        return memory_store
    return RedisStore(client)
