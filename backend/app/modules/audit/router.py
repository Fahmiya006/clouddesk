"""GET /orgs/{org_id}/audit-logs: who did what, and when (admins and owners only)."""

import uuid
from datetime import datetime
from typing import Annotated, Any

from fastapi import APIRouter, Query
from pydantic import AwareDatetime, BaseModel

from app.core.schemas import ORMModel
from app.modules.audit import service
from app.modules.auth.dependencies import DbSession
from app.modules.orgs.dependencies import AdminAccess

router = APIRouter(prefix="/orgs/{org_id}/audit-logs", tags=["audit"])


class AuditLogOut(ORMModel):
    id: int
    created_at: datetime
    actor_user_id: uuid.UUID | None
    action: str
    target_type: str
    target_id: str | None
    details: dict[str, Any] | None
    ip_address: str | None


class AuditLogPage(BaseModel):
    items: list[AuditLogOut]
    next_cursor: str | None
    has_more: bool


@router.get("", response_model=AuditLogPage)
def list_audit_logs(
    access: AdminAccess,
    db: DbSession,
    action: Annotated[str | None, Query(max_length=60, description="e.g. incident")] = None,
    actor_user_id: uuid.UUID | None = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[int | None, Query(ge=1)] = None,
):
    return service.search(
        db,
        access.org_id,
        limit=limit,
        cursor=cursor,
        action=action,
        actor_user_id=actor_user_id,
        start=start,
        end=end,
    )
