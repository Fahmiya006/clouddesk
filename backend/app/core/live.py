"""Live updates: push new metrics, server status and alerts to open dashboards.

How an event travels:

    agent -> POST /ingest/metrics -> publish(org_id, "metrics", {...})
          -> Redis channel "cd:live:<org_id>"   (when REDIS_URL is set)
          -> every API process's relay -> LocalHub -> the SSE streams of THAT org only

REDIS_URL is optional, like everywhere else in CloudDesk:
- Set: Redis Pub/Sub. Events from any API worker or Celery worker reach every
  dashboard, whichever worker/server it is connected to. A free Upstash URL works.
- Empty: in-memory fallback. publish() hands the event straight to this process's
  hub. Perfect for local development with one API process; events published by a
  separate Celery worker process don't reach dashboards (they still appear on the
  next page load, and the dashboard re-fetches when it gets any event).

Tenant isolation: an event is published to exactly one organisation's channel, and a
browser can only subscribe to an org it is a member of (checked by require_role on the
stream endpoint, and re-checked while the stream stays open).

publish() never raises: live updates are a nice-to-have and must never break ingest.
"""

import asyncio
import json
import logging
import threading
import uuid
from typing import Any

import redis
import redis.asyncio as aioredis

from app.core.config import get_settings
from app.core.models import utcnow
from app.core.redis import get_redis

logger = logging.getLogger(__name__)

CHANNEL_PREFIX = "cd:live:"
QUEUE_SIZE = 200  # per browser; a slow client drops its oldest events, never blocks others


class LocalHub:
    """In-process fan-out: org_id -> the queues of the streams open in this process.

    Thread-safe: publish() runs in FastAPI's thread pool, while each stream's queue
    belongs to the asyncio event loop, so delivery goes through call_soon_threadsafe.
    """

    def __init__(self) -> None:
        self._subscribers: dict[str, set[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
        self._lock = threading.Lock()

    def subscribe(self, org_id: uuid.UUID | str) -> asyncio.Queue:
        queue: asyncio.Queue = asyncio.Queue(maxsize=QUEUE_SIZE)
        with self._lock:
            self._subscribers.setdefault(str(org_id), set()).add(
                (asyncio.get_running_loop(), queue)
            )
        return queue

    def unsubscribe(self, org_id: uuid.UUID | str, queue: asyncio.Queue) -> None:
        with self._lock:
            subs = self._subscribers.get(str(org_id), set())
            for item in [s for s in subs if s[1] is queue]:
                subs.discard(item)
            if not subs:
                self._subscribers.pop(str(org_id), None)

    def subscriber_count(self, org_id: uuid.UUID | str | None = None) -> int:
        with self._lock:
            if org_id is not None:
                return len(self._subscribers.get(str(org_id), ()))
            return sum(len(s) for s in self._subscribers.values())

    def deliver(self, org_id: uuid.UUID | str, message: str) -> None:
        with self._lock:
            targets = list(self._subscribers.get(str(org_id), ()))
        for loop, queue in targets:
            try:
                loop.call_soon_threadsafe(_put_latest, queue, message)
            except RuntimeError:  # that loop has closed (e.g. a finished test)
                self.unsubscribe(org_id, queue)


def _put_latest(queue: asyncio.Queue, message: str) -> None:
    if queue.full():
        try:
            queue.get_nowait()  # drop the oldest; live data is only useful when fresh
        except asyncio.QueueEmpty:
            pass
    queue.put_nowait(message)


hub = LocalHub()


def channel(org_id: uuid.UUID | str) -> str:
    return f"{CHANNEL_PREFIX}{org_id}"


def encode(org_id: uuid.UUID | str, event_type: str, data: dict[str, Any]) -> str:
    return json.dumps(
        {"type": event_type, "org_id": str(org_id), "at": utcnow().isoformat(), **data},
        default=str,
        separators=(",", ":"),
    )


def publish(org_id: uuid.UUID | str, event_type: str, data: dict[str, Any]) -> None:
    """Send one event to every open dashboard of this organisation. Never raises."""
    try:
        message = encode(org_id, event_type, data)
        client = get_redis()
        if client is not None:
            try:
                client.publish(channel(org_id), message)
                return
            except redis.RedisError:
                logger.warning("Live event not sent through Redis; delivering locally only")
        hub.deliver(org_id, message)
    except Exception:  # noqa: BLE001  (live updates must never break the caller)
        logger.exception("Could not publish live event %s", event_type)


# --- Redis relay: one pattern subscription per API process ------------------------------


class RedisRelay:
    """Listens to "cd:live:*" on Redis and hands each message to the LocalHub.

    One connection per process (not per browser), which keeps a free Upstash plan's
    connection count tiny. Reconnects with back-off if Redis goes away.
    """

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self._loop: asyncio.AbstractEventLoop | None = None

    def ensure_started(self) -> None:
        url = get_settings().redis_url.strip()
        if not url:
            return  # in-memory mode: publish() delivers locally
        loop = asyncio.get_running_loop()
        if self._task is not None and not self._task.done() and self._loop is loop:
            return
        self._loop = loop
        self._task = loop.create_task(self._run(url), name="clouddesk-live-relay")

    async def _run(self, url: str) -> None:
        delay = 1.0
        while True:
            client = aioredis.Redis.from_url(url, decode_responses=True, health_check_interval=30)
            pubsub = client.pubsub()
            try:
                await pubsub.psubscribe(f"{CHANNEL_PREFIX}*")
                delay = 1.0
                async for message in pubsub.listen():
                    if message.get("type") != "pmessage":
                        continue
                    org_id = str(message["channel"])[len(CHANNEL_PREFIX) :]
                    hub.deliver(org_id, message["data"])
            except asyncio.CancelledError:
                raise
            except Exception as exc:  # noqa: BLE001
                logger.warning("Live relay lost Redis (%s); retrying in %.0fs", exc, delay)
            finally:
                try:
                    await pubsub.aclose()
                    await client.aclose()
                except Exception:  # noqa: BLE001
                    pass
            await asyncio.sleep(delay)
            delay = min(delay * 2, 30)


relay = RedisRelay()
