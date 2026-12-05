"""Authenticates the agent by its key: "Authorization: Bearer cd_agent_...".

The server is identified ONLY by the key, never by anything in the body,
so one customer's agent can never write data into another server.
"""

from typing import Annotated

from fastapi import Depends, Request

from app.core.exceptions import UnauthorizedError
from app.core.models import utcnow
from app.core.rate_limit import enforce_rate_limit
from app.core.request_context import resolve_client_ip
from app.modules.api_keys import service as key_service
from app.modules.auth.dependencies import DbSession
from app.modules.orgs.models import Organization
from app.modules.servers.models import Server

# Per IP, before any key lookup. Generous, because many agents can share one office
# or NAT address (each agent normally sends ~2-3 requests a minute).
INGEST_PER_IP_PER_MINUTE = 600


def get_agent_server(request: Request, db: DbSession) -> Server:
    # (Body size is limited to 64 KB by BodySizeLimitMiddleware in core/middleware.py.)
    # Stops floods of fake keys from hammering the database.
    ip = resolve_client_ip(request) or "unknown"
    enforce_rate_limit(f"rl:ingest-ip:{ip}", limit=INGEST_PER_IP_PER_MINUTE, window_seconds=60)

    scheme, _, raw_key = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not raw_key:
        raise UnauthorizedError("Missing agent key.")

    key = key_service.find_active_agent_key(db, raw_key.strip())
    server = db.get(Server, key.server_id) if key else None
    org = db.get(Organization, key.org_id) if key else None
    if (
        key is None
        or server is None
        or server.org_id != key.org_id
        or org is None
        or org.deleted_at is not None  # keys stop working when their org is deleted
    ):
        raise UnauthorizedError("Invalid or revoked agent key.")

    # Max 10 requests per minute per key (an agent normally sends ~2-3).
    enforce_rate_limit(f"rl:ingest:{key.id}", limit=10, window_seconds=60)

    key.last_used_at = utcnow()
    return server


AgentServer = Annotated[Server, Depends(get_agent_server)]
