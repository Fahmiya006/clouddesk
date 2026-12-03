"""Request middleware: gives each request an ID and logs one line per request.

The request ID is returned in the "X-Request-ID" header and inside error
responses, so a user's error report can be matched to our logs.
"""

import logging
import time
import uuid

from fastapi import FastAPI, Request

logger = logging.getLogger("app.request")


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = request_id
        start = time.perf_counter()

        response = await call_next(request)

        duration_ms = (time.perf_counter() - start) * 1000
        response.headers["X-Request-ID"] = request_id
        logger.info(
            "%s %s -> %s (%.1f ms) [%s]",
            request.method,
            request.url.path,
            response.status_code,
            duration_ms,
            request_id,
        )
        return response
