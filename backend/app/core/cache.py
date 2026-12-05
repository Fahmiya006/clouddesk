"""Short-lived response cache for busy, read-only dashboard endpoints.

Why: every open dashboard polls the overview, the server list and the charts. The
answers only change when new data arrives, so we keep each answer for 30-60 seconds
in Redis (or in memory when REDIS_URL is empty) and share it between users and workers.

Invalidation uses a per-organisation version number:
    cache:v:<org_id>                      -> "7"
    cache:<org_id>:7:<endpoint>:<params>  -> the cached JSON
New metrics, alerts, check results, or any change made through the API call
invalidate_org(), which bumps the version. Old entries are never read again and
simply expire. One INCR invalidates everything for the org, on every worker.

A cache problem never breaks a request: if Redis fails we just compute the answer.
"""

import hashlib
import json
import logging
import re
import uuid
from collections.abc import Callable
from typing import Any

import redis
from fastapi import FastAPI, Request
from pydantic import TypeAdapter
from starlette.concurrency import run_in_threadpool

from app.core.config import get_settings
from app.core.redis import get_store

logger = logging.getLogger(__name__)

VERSION_TTL_SECONDS = 24 * 3600  # far longer than any cached entry lives
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


def _version_key(org_id: uuid.UUID | str) -> str:
    return f"cache:v:{org_id}"


def _params_digest(params: dict[str, Any]) -> str:
    raw = json.dumps(params, sort_keys=True, default=str)
    return hashlib.sha256(raw.encode()).hexdigest()[:16]


def invalidate_org(org_id: uuid.UUID | str) -> None:
    """Forget every cached answer for this organisation (new data arrived)."""
    try:
        get_store().incr(_version_key(org_id), VERSION_TTL_SECONDS)
    except redis.RedisError:
        logger.warning("Cache invalidation failed for org %s (Redis error)", org_id)


def cached[T](
    org_id: uuid.UUID,
    name: str,
    params: dict[str, Any],
    response_type: type[T] | Any,
    compute: Callable[[], Any],
    ttl_seconds: int | None = None,
) -> T:
    """Return a cached answer, or compute it, store it for ttl_seconds and return it.

    `response_type` is the endpoint's response model; it turns the answer into
    JSON for storage and back into the same model on a hit.
    `params` must hold every input that changes the answer (query parameters).
    """
    settings = get_settings()
    ttl = settings.cache_ttl_seconds if ttl_seconds is None else ttl_seconds
    adapter = TypeAdapter(response_type)
    if ttl <= 0:
        return adapter.validate_python(compute(), from_attributes=True)

    store = get_store()
    key = None
    try:
        version = store.get(_version_key(org_id)) or "0"
        key = f"cache:{org_id}:{version}:{name}:{_params_digest(params)}"
        hit = store.get(key)
        if hit is not None:
            return adapter.validate_json(hit)
    except redis.RedisError:
        logger.warning("Cache read failed for %s (Redis error); computing", name)

    value = adapter.validate_python(compute(), from_attributes=True)
    if key is not None:
        try:
            store.set(key, adapter.dump_json(value).decode(), ttl)
        except redis.RedisError:
            logger.warning("Cache write failed for %s (Redis error)", name)
    return value


# Any successful change made through the API to /orgs/<id>/... (new server, alert
# acknowledged, rule muted, ...) invalidates that organisation's cache.
def register_cache_invalidation(app: FastAPI) -> None:
    pattern = re.compile(
        rf"^{re.escape(get_settings().api_v1_prefix)}/orgs/"
        r"([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12})(?:/|$)"
    )

    @app.middleware("http")
    async def invalidate_after_writes(request: Request, call_next):
        response = await call_next(request)
        if request.method not in SAFE_METHODS and response.status_code < 400:
            match = pattern.match(request.url.path)
            if match:
                await run_in_threadpool(invalidate_org, match.group(1).lower())
        return response
