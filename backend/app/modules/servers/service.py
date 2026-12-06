"""Server logic. Every function takes org_id and filters by it (tenant isolation)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.pagination import PageParams, paginate
from app.modules.alerts import service as alert_service
from app.modules.api_keys import service as key_service
from app.modules.audit import service as audit
from app.modules.billing import service as billing
from app.modules.servers.models import Server
from app.modules.servers.schemas import ServerCreate, ServerUpdate


def create_server(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID, data: ServerCreate
) -> tuple[Server, str]:
    billing.ensure_can_add_server(db, org_id)  # Free plan: up to 3 servers
    server = Server(org_id=org_id, name=data.name, tags=data.tags, created_by=user_id)
    db.add(server)
    db.flush()
    raw_key = key_service.create_agent_key(db, org_id, server.id, user_id, f"{data.name} agent")
    alert_service.create_default_rule(db, org_id, user_id, server=server)
    audit.record(db, org_id, "server.created", "server", server.id, user_id, {"name": data.name})
    db.commit()
    db.refresh(server)
    return server, raw_key


def list_servers(db: Session, org_id: uuid.UUID, params: PageParams) -> dict:
    return paginate(db, select(Server).where(Server.org_id == org_id), Server.id, params)


def get_server(db: Session, org_id: uuid.UUID, server_id: uuid.UUID) -> Server:
    server = db.scalar(select(Server).where(Server.id == server_id, Server.org_id == org_id))
    if server is None:
        raise NotFoundError("Server not found.")
    return server


def update_server(
    db: Session,
    org_id: uuid.UUID,
    server_id: uuid.UUID,
    data: ServerUpdate,
    user_id: uuid.UUID | None = None,
) -> Server:
    server = get_server(db, org_id, server_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    audit.record(
        db, org_id, "server.updated", "server", server.id, user_id, {"changed": sorted(changes)}
    )
    for field, value in changes.items():
        setattr(server, field, value)
    db.commit()
    db.refresh(server)
    return server


def delete_server(
    db: Session, org_id: uuid.UUID, server_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> None:
    server = get_server(db, org_id, server_id)
    audit.record(db, org_id, "server.deleted", "server", server.id, user_id, {"name": server.name})
    db.delete(server)  # its keys and metrics are deleted by ON DELETE CASCADE
    db.commit()


def rotate_agent_key(
    db: Session, org_id: uuid.UUID, server_id: uuid.UUID, user_id: uuid.UUID
) -> str:
    server = get_server(db, org_id, server_id)
    key_service.revoke_server_keys(db, server.id)
    raw = key_service.create_agent_key(db, org_id, server.id, user_id, f"{server.name} agent")
    audit.record(db, org_id, "server.agent_key_rotated", "server", server.id, user_id)
    db.commit()
    return raw
