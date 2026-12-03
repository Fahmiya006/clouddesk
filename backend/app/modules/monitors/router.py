"""Application (website / API) monitor endpoints: /orgs/{org_id}/monitors."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from app.core.pagination import Page, PageParams, page_params
from app.modules.auth.dependencies import DbSession
from app.modules.monitors import service
from app.modules.monitors.schemas import MonitorCreate, MonitorOut, MonitorUpdate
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
    return service.update_monitor(db, access.org_id, monitor_id, data)


@router.delete("/{monitor_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession) -> None:
    service.delete_monitor(db, access.org_id, monitor_id)


@router.post("/{monitor_id}/pause", response_model=MonitorOut)
def pause_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.pause_monitor(db, access.org_id, monitor_id)


@router.post("/{monitor_id}/resume", response_model=MonitorOut)
def resume_monitor(monitor_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.resume_monitor(db, access.org_id, monitor_id)
