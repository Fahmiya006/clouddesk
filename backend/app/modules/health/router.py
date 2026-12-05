"""Health endpoints.

- /health/live:  "is the process running?" (no dependencies checked)
- /health/ready: "can it do real work?" (checks the database, and Redis if configured)
"""

from typing import Annotated

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import ServiceUnavailableError
from app.modules.health import service
from app.modules.health.schemas import LiveResponse, ReadyResponse

router = APIRouter(prefix="/health", tags=["health"])


@router.get("/live", response_model=LiveResponse)
def live() -> LiveResponse:
    return LiveResponse()


@router.get("/ready", response_model=ReadyResponse)
def ready(db: Annotated[Session, Depends(get_db)]) -> ReadyResponse:
    if not service.is_database_reachable(db):
        raise ServiceUnavailableError("Database is not reachable.")
    if not service.is_redis_configured():
        return ReadyResponse(redis="disabled")
    if not service.is_redis_reachable():
        raise ServiceUnavailableError("Redis is not reachable.")
    return ReadyResponse()
