"""Authenticates the agent by its key: "Authorization: Bearer cd_agent_...".

The server is identified ONLY by the key, never by anything in the body,
so one customer's agent can never write data into another server.
"""

from typing import Annotated

from fastapi import Depends, Request

from app.core.exceptions import AppError, UnauthorizedError
from app.core.models import utcnow
from app.modules.api_keys import service as key_service
from app.modules.auth.dependencies import DbSession
from app.modules.servers.models import Server

MAX_BODY_BYTES = 64 * 1024


class PayloadTooLargeError(AppError):
    status_code = 413
    code = "payload_too_large"


def get_agent_server(request: Request, db: DbSession) -> Server:
    content_length = request.headers.get("content-length")
    if content_length and content_length.isdigit() and int(content_length) > MAX_BODY_BYTES:
        raise PayloadTooLargeError("Request body is larger than 64 KB.")

    scheme, _, raw_key = request.headers.get("authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not raw_key:
        raise UnauthorizedError("Missing agent key.")

    key = key_service.find_active_agent_key(db, raw_key.strip())
    server = db.get(Server, key.server_id) if key else None
    if key is None or server is None or server.org_id != key.org_id:
        raise UnauthorizedError("Invalid or revoked agent key.")

    key.last_used_at = utcnow()
    return server


AgentServer = Annotated[Server, Depends(get_agent_server)]
