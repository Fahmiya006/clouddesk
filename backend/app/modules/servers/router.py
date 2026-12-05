"""Server registration and management: /orgs/{org_id}/servers."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, status

from app.core.cache import cached
from app.core.pagination import Page, PageParams, page_params
from app.modules.auth.dependencies import DbSession
from app.modules.orgs.dependencies import AdminAccess, MemberAccess, ViewerAccess
from app.modules.servers import service
from app.modules.servers.schemas import (
    AgentKeyOut,
    ServerCreate,
    ServerCreatedOut,
    ServerOut,
    ServerUpdate,
)

router = APIRouter(prefix="/orgs/{org_id}/servers", tags=["servers"])


@router.get("", response_model=Page[ServerOut])
def list_servers(
    access: ViewerAccess, db: DbSession, params: Annotated[PageParams, Depends(page_params)]
):
    """Server list with health status. Cached ~30 s; agent data and edits clear it."""
    return cached(
        access.org_id,
        "servers",
        params.model_dump(),
        Page[ServerOut],
        lambda: service.list_servers(db, access.org_id, params),
    )


@router.post("", response_model=ServerCreatedOut, status_code=status.HTTP_201_CREATED)
def create_server(data: ServerCreate, access: MemberAccess, db: DbSession):
    server, key = service.create_server(db, access.org_id, access.user_id, data)
    return ServerCreatedOut(server=ServerOut.model_validate(server), agent_key=key)


@router.get("/{server_id}", response_model=ServerOut)
def get_server(server_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    return service.get_server(db, access.org_id, server_id)


@router.patch("/{server_id}", response_model=ServerOut)
def update_server(server_id: uuid.UUID, data: ServerUpdate, access: MemberAccess, db: DbSession):
    return service.update_server(db, access.org_id, server_id, data, access.user_id)


@router.delete("/{server_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_server(server_id: uuid.UUID, access: MemberAccess, db: DbSession) -> None:
    service.delete_server(db, access.org_id, server_id, access.user_id)


@router.post("/{server_id}/rotate-key", response_model=AgentKeyOut)
def rotate_key(server_id: uuid.UUID, access: AdminAccess, db: DbSession):
    return AgentKeyOut(
        agent_key=service.rotate_agent_key(db, access.org_id, server_id, access.user_id)
    )
