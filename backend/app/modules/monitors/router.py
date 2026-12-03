"""Application (website / API) monitor endpoints: /orgs/{org_id}/monitors."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status
from pydantic import AwareDatetime

from app.core.pagination import Page, PageParams, page_params
from app.modules.auth.dependencies import DbSession
from app.modules.monitors import service, stats
from app.modules.monitors.schemas import (
    CheckResultPage,
    MonitorCreate,
    MonitorOut,
    MonitorUpdate,
    ResponseTimeSeries,
    UptimeOut,
)
from app.modules.orgs.dependencies import MemberAccess, ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/monitors", tags=["monitors"])

StatusFilter = Literal["pending", "up", "down", "paused"]


@router.get("", response_model=Page[MonitorOut])
def list_monitors(
    access: ViewerAccess,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    status_filter: Annotated[StatusFilter | None, Query(alias="status")] = None,
    q: Annotated[str | None, Query(max_length=100)] = None,
):
    return service.list_monitors(db, access.org_id, params, status_filter, q)


@router.post("", response_model=MonitorOut, status_code=status.HTTP_201_CREATED)
def create_monitor(data: MonitorCreate, access: MemberAccess, db: DbSession):
    return service.create_monitor(db, access.org_id, access.user_id, data)


@router.get("/{monitor_id}", response_model=MonitorOut)
def get_monitor(monitor_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    return service.get_monitor(db, access.org_id, monitor_id)


@router.patch("/{monitor_id}", response_model=MonitorOut)
def update_monitor(monitor_id: uuid.UUID, data: MonitorUpdate, access: MemberAccess, db: DbSession):
    return service.update_monitor(db, access.org_id, monitor_id, data, access.user_id)


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession) -> None:
    service.delete_monitor(db, access.org_id, monitor_id, access.user_id)


@router.post("/{monitor_id}/pause", response_model=MonitorOut)
def pause_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.pause_monitor(db, access.org_id, monitor_id, access.user_id)


@router.post("/{monitor_id}/resume", response_model=MonitorOut)
def resume_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.resume_monitor(db, access.org_id, monitor_id, access.user_id)


@router.get("/{monitor_id}/uptime", response_model=UptimeOut)
def get_uptime(monitor_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    service.get_monitor(db, access.org_id, monitor_id)
    return stats.uptime_summary(db, monitor_id)


@router.get("/{monitor_id}/response-times", response_model=ResponseTimeSeries)
def get_response_times(
    monitor_id: uuid.UUID,
    access: ViewerAccess,
    db: DbSession,
    range_name: Annotated[Literal["1h", "24h", "7d", "30d"], Query(alias="range")] = "24h",
):
    service.get_monitor(db, access.org_id, monitor_id)
    return stats.response_time_series(db, monitor_id, range_name)


@router.get("/{monitor_id}/results", response_model=CheckResultPage)
def list_results(
    monitor_id: uuid.UUID,
    access: ViewerAccess,
    db: DbSession,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[int | None, Query(ge=1)] = None,
    start: Annotated[AwareDatetime | None, Query(alias="from")] = None,
    end: Annotated[AwareDatetime | None, Query(alias="to")] = None,
):
    """Raw check history (newest first), including failed checks and their errors."""
    return service.list_check_results(db, access.org_id, monitor_id, limit, cursor, start, end)
