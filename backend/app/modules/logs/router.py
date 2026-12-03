"""Log search: GET /orgs/{org_id}/logs (JSON or CSV)."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.core.export import csv_response
from app.modules.auth.dependencies import DbSession
from app.modules.logs import service
from app.modules.logs.schemas import Level, LogPage, LogRecordOut, Source
from app.modules.orgs.dependencies import ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/logs", tags=["logs"])

CSV_COLUMNS = ["id", "created_at", "level", "source", "message", "server_id", "monitor_id"]


@router.get("", response_model=LogPage)
def search_logs(
    access: ViewerAccess,
    db: DbSession,
    level: Annotated[Level | None, Query(description="Minimum level, e.g. warning")] = None,
    source: Source | None = None,
    q: Annotated[str | None, Query(max_length=200, description="Text search")] = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    server_id: uuid.UUID | None = None,
    monitor_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[int | None, Query(ge=1)] = None,
    format: Literal["json", "csv"] = "json",
):
    """Newest first. With format=csv, returns up to 10,000 matching records as a file."""
    page = service.search(
        db,
        access.org_id,
        limit=10_000 if format == "csv" else limit,
        cursor=cursor,
        min_level=level,
        source=source,
        q=q,
        start=start,
        end=end,
        server_id=server_id,
        monitor_id=monitor_id,
    )
    if format == "csv":
        rows = [LogRecordOut.model_validate(r).model_dump() for r in page["items"]]
        return csv_response(rows, CSV_COLUMNS, "clouddesk-logs.csv")
    return page
