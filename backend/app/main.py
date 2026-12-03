"""Entry point: builds the FastAPI application.

Run locally with:  uvicorn app.main:app --reload
"""

import logging

from fastapi import FastAPI

from app.core.config import get_settings
from app.core.exceptions import register_exception_handlers
from app.core.logging import setup_logging
from app.core.middleware import register_middleware
from app.modules.health.router import router as health_router

logger = logging.getLogger(__name__)


def create_app() -> FastAPI:
    """Application factory: one place where the app is assembled."""
    settings = get_settings()
    setup_logging(settings.log_level)

    is_production = settings.environment == "production"
    app = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        # Interactive API docs are on in development, off in production.
        docs_url=None if is_production else "/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/openapi.json",
    )

    register_middleware(app)
    register_exception_handlers(app)

    # Each feature module adds its router here.
    app.include_router(health_router, prefix=settings.api_v1_prefix)

    logger.info("%s started (environment=%s)", settings.app_name, settings.environment)
    return app


app = create_app()
