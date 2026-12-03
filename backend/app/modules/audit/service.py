"""Write audit records. The caller commits, so the record is saved in the same
transaction as the change it describes (both happen, or neither)."""

import uuid
from typing import Any

from sqlalchemy.orm import Session

from app.core.redaction import redact
from app.core.request_context import client_ip
from app.modules.audit.models import AuditLog


def record(
    db: Session,
    org_id: uuid.UUID | None,
    action: str,
    target_type: str,
    target_id: Any = None,
    actor_user_id: uuid.UUID | None = None,
    details: dict[str, Any] | None = None,
) -> None:
    db.add(
        AuditLog(
            org_id=org_id,
            actor_user_id=actor_user_id,
            action=action,
            target_type=target_type,
            target_id=str(target_id) if target_id is not None else None,
            details=redact(details) if details else None,
            ip_address=client_ip.get(),  # None for background jobs
        )
    )


def search(
    db: Session,
    org_id: uuid.UUID,
    *,
    limit: int,
    cursor: int | None = None,
    action: str | None = None,
    actor_user_id: uuid.UUID | None = None,
    start=None,
    end=None,
) -> dict:
    """The org's audit trail, newest first."""
    from sqlalchemy import select

    stmt = select(AuditLog).where(AuditLog.org_id == org_id)
    if cursor is not None:
        stmt = stmt.where(AuditLog.id < cursor)
    if action:
        # "incident" matches incident.opened, incident.resolved, ...
        stmt = stmt.where(AuditLog.action.startswith(action, autoescape=True))
    if actor_user_id:
        stmt = stmt.where(AuditLog.actor_user_id == actor_user_id)
    if start:
        stmt = stmt.where(AuditLog.created_at >= start)
    if end:
        stmt = stmt.where(AuditLog.created_at < end)
    rows = list(db.scalars(stmt.order_by(AuditLog.id.desc()).limit(limit + 1)))
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": items,
        "next_cursor": str(items[-1].id) if has_more else None,
        "has_more": has_more,
    }
