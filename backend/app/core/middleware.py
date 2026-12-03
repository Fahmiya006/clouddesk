"""Request middleware: gives each request an ID and logs one line per request.

The request ID is returned in the "X-Request-ID" header and inside error
responses, so a user's error report can be matched to our logs.
"""

import logging
import time
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.core import request_context as ctx
from app.core.config import get_settings

logger = logging.getLogger("app.request")


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
MAX_BODY_BYTES = 1024 * 1024  # 1 MB for normal API requests
MAX_INGEST_BODY_BYTES = 64 * 1024  # 64 KB for agent data (API_DESIGN.md)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",  # browsers must trust our Content-Type
    "X-Frame-Options": "DENY",  # no embedding in other sites' frames (clickjacking)
    "Referrer-Policy": "no-referrer",
    "Strict-Transport-Security": "max-age=31536000; includeSubDomains",  # HTTPS only
}
# A strict Content-Security-Policy for API responses. Not for /docs, which loads
# the Swagger UI scripts from a CDN.
API_CSP = "default-src 'none'; frame-ancestors 'none'"


class BodySizeLimitMiddleware:
    """Refuses request bodies that are too large, even when sent in chunks
    (chunked uploads have no Content-Length header to check up front)."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = (
            MAX_INGEST_BODY_BYTES if scope["path"].startswith("/api/v1/ingest") else MAX_BODY_BYTES
        )
        declared = dict(scope.get("headers", [])).get(b"content-length")
        if declared and declared.isdigit() and int(declared) > limit:
            return await self._reject(scope, receive, send, limit)

        # Read the body ourselves, counting bytes, then replay it to the app.
        chunks, size, more = [], 0, True
        while more:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            size += len(chunk)
            if size > limit:
                return await self._reject(scope, receive, send, limit)
            chunks.append(chunk)
            more = message.get("more_body", False)
        body = b"".join(chunks)
        sent = False

        async def replay():
            nonlocal sent
            if not sent:
                sent = True
                return {"type": "http.request", "body": body, "more_body": False}
            return await receive()

        await self.app(scope, replay, send)

    @staticmethod
    async def _reject(scope, receive, send, limit):
        response = JSONResponse(
            status_code=413,
            content={
                "error": {
                    "code": "payload_too_large",
                    "message": f"Request body is larger than {limit // 1024} KB.",
                    "details": [],
                    "request_id": None,
                }
            },
        )
        await response(scope, receive, send)


def register_middleware(app: FastAPI) -> None:
    allowed_origins = get_settings().allowed_origins_list

    @app.middleware("http")
    async def origin_check(request: Request, call_next):
        """CSRF protection: reject state-changing browser requests from other websites.

        Browsers always send an Origin header on POST/PATCH/DELETE. Tools like curl
        and the agent don't send one, and they don't use cookies, so they're allowed.
        """
        origin = request.headers.get("origin")
        if request.method not in SAFE_METHODS and origin:
            own_origin = f"{request.url.scheme}://{request.headers.get('host', '')}"
            if origin != own_origin and origin not in allowed_origins:
                return JSONResponse(
                    status_code=403,
                    content={
                        "error": {
                            "code": "forbidden",
                            "message": "Cross-site request blocked.",
                            "details": [],
                            "request_id": getattr(request.state, "request_id", None),
                        }
                    },
                )
        return await call_next(request)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Content-Security-Policy"] = API_CSP
            response.headers["Cache-Control"] = "no-store"  # API data is never cached
        return response

    app.add_middleware(BodySizeLimitMiddleware)

    # CORS: lets the frontend dev server (another origin) call the API with cookies.
    app.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type", "Authorization"],
        expose_headers=["X-Request-ID"],
    )

    @app.middleware("http")
    async def request_context(request: Request, call_next):
        request_id = f"req_{uuid.uuid4().hex[:12]}"
        request.state.request_id = request_id
        ctx.request_id.set(request_id)
        ctx.client_ip.set(request.client.host if request.client else None)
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
