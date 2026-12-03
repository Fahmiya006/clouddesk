"""Per-request values (client IP, request ID) that deeper code like the audit log
can read without passing them through every function.

ContextVars are isolated per request, even when requests run in parallel.
"""

from contextvars import ContextVar

client_ip: ContextVar[str | None] = ContextVar("client_ip", default=None)
request_id: ContextVar[str | None] = ContextVar("request_id", default=None)
