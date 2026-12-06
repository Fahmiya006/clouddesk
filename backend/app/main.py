"""Entry point: builds the FastAPI application.

Run locally with:  uvicorn app.main:app --reload
"""

import logging
import threading
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.core.cache import register_cache_invalidation
from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import register_middleware
from app.modules.alerts.router import alerts_router, rules_router
from app.modules.analytics.router import router as analytics_router
from app.modules.audit.router import router as audit_router
from app.modules.auth.router import router as auth_router
from app.modules.aws.router import router as aws_router
from app.modules.correlation.router import router as correlation_router
from app.modules.health.router import router as health_router
from app.modules.incidents.router import router as incidents_router
from app.modules.ingest.router import router as ingest_router
from app.modules.insights.router import router as insights_router
from app.modules.live.router import router as live_router
from app.modules.logs.router import router as logs_router
from app.modules.monitors.router import router as monitors_router
from app.modules.orgs.router import router as orgs_router
from app.modules.servers.router import router as servers_router
from app.modules.users.router import router as users_router

logger = logging.getLogger(__name__)

# Every feature module's router. Tests walk this list to check tenant isolation.
API_ROUTERS = (
    health_router,
    auth_router,
    users_router,
    orgs_router,
    servers_router,
    monitors_router,
    rules_router,
    alerts_router,
    incidents_router,
    analytics_router,
    insights_router,
    correlation_router,
    logs_router,
    audit_router,
    ingest_router,
    live_router,
    aws_router,
)


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    """Start the in-process background jobs when RUN_JOBS_IN_API=true."""
    stop = threading.Event()
    if get_settings().run_jobs_in_api:
        from app.workers import in_process

        in_process.start(stop)
    try:
        yield
    finally:
        stop.set()


def create_app() -> FastAPI:
    """Application factory: one place where the app is assembled."""
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_format)

    is_production = settings.environment == "production"
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        # Interactive API docs are on in development, off in production.
        docs_url=None if is_production else "/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/openapi.json",
        lifespan=lifespan,
    )

    register_middleware(app)
    register_cache_invalidation(app)
    register_exception_handlers(app)

    # Each feature module adds its router here.
    for router in API_ROUTERS:
        app.include_router(router, prefix=settings.api_v1_prefix)

    logger.info("%s started (environment=%s)", settings.app_name, settings.environment)
    return app


app = create_app()
