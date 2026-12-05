"""Per-request values (client IP, request ID) that deeper code like the audit log
can read without passing them through every function.

ContextVars are isolated per request, even when requests run in parallel.
"""

import ipaddress
from contextvars import ContextVar

from starlette.requests import Request

from app.core.config import get_settings

client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)


def resolve_client_ip(request: Request) -> str | None:
    """The visitor's IP address.

    Normally the connection address (already corrected by --proxy-headers for the
    proxies listed in FORWARDED_ALLOW_IPS). On platforms whose own proxy sets a
    trusted header with the real visitor IP (CLIENT_IP_HEADER, e.g. True-Client-IP
    on Render), that header is used instead. Invalid values are ignored.
    """
    header = get_settings().client_ip_header.strip()
    if header:
        raw = request.headers.get(header, "").split(",")[0].strip()
        try:
            return str(ipaddress.ip_address(raw))
        except ValueError:
            pass
    return request.client.host if request.client else None
