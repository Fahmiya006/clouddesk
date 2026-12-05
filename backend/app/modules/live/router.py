"""GET /orgs/{org_id}/live: a Server-Sent Events stream of this organisation's events.

Why SSE and not WebSockets: the dashboard only needs server -> browser updates. SSE is
plain HTTP, so it goes through the same cookie login, the same org membership check
(require_role) and the same proxies (Next.js, Caddy, nginx, Render) as every other
endpoint, and the browser's EventSource reconnects by itself.

Event payloads (JSON, in the "data:" line):
    {"type": "hello", ...}                        once, when connected
    {"type": "metrics", "server_id", "server_name", "status", "point": {...}}
    {"type": "server_status", "server_id", "server_name", "status"}
    {"type": "alert", "alert_id", "rule_name", "status", "severity", "message", ...}
    {"type": "monitor", "monitor_id", "monitor_name", "status", "response_time_ms"}
"""

import asyncio
import time

from fastapi import APIRouter, Request
from fastapi.responses import StreamingResponse
from starlette.concurrency import run_in_threadpool

from app.core import live
from app.core.database import SessionLocal
from app.core.rate_limit import enforce_rate_limit
from app.modules.orgs import service as org_service
from app.modules.orgs.dependencies import LiveViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/live", tags=["live"])

PING_SECONDS = 15.0  # keeps proxies from closing an idle connection
RECHECK_SECONDS = 60.0  # a removed member's open stream closes within a minute
CONNECTS_PER_MINUTE = 30  # per user: page reloads and reconnects, not a flood


def _still_member(org_id, user_id) -> bool:
    with SessionLocal() as db:
        return org_service.get_membership(db, org_id, user_id) is not None


def _sse(data: str, event_id: int | None = None) -> str:
    head = f"id: {event_id}\n" if event_id is not None else ""
    return f"{head}data: {data}\n\n"


@router.get("", response_class=StreamingResponse)
async def stream(request: Request, access: LiveViewerAccess) -> StreamingResponse:
    org_id, user_id = access.org_id, access.user_id
    await run_in_threadpool(enforce_rate_limit, f"rl:live:{user_id}", CONNECTS_PER_MINUTE, 60)
    queue = live.hub.subscribe(org_id)
    live.relay.ensure_started()

    async def events():
        counter = 0
        next_check = time.monotonic() + RECHECK_SECONDS
        try:
            yield "retry: 3000\n\n"  # browser reconnects after 3 s if the stream drops
            yield _sse(live.encode(org_id, "hello", {"transport": _transport()}))
            while True:
                if await request.is_disconnected():
                    break
                if time.monotonic() >= next_check:
                    next_check = time.monotonic() + RECHECK_SECONDS
                    if not await run_in_threadpool(_still_member, org_id, user_id):
                        yield _sse(live.encode(org_id, "revoked", {}))
                        break
                try:
                    message = await asyncio.wait_for(queue.get(), timeout=PING_SECONDS)
                except TimeoutError:
                    yield ": ping\n\n"
                    continue
                counter += 1
                yield _sse(message, counter)
        finally:
            live.hub.unsubscribe(org_id, queue)

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",  # no proxy caching or gzip buffering
            "X-Accel-Buffering": "no",  # nginx: send each event immediately
            "Connection": "keep-alive",
        },
    )


def _transport() -> str:
    from app.core.redis import get_redis

    return "redis" if get_redis() is not None else "memory"
