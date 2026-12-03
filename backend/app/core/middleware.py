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

from app.core.config import get_settings

logger = logging.getLogger("app.request")


SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}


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
