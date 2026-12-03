"""Monitor logic. Every query filters by org_id (tenant isolation)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.models import utcnow
from app.core.pagination import PageParams, paginate
from app.modules.monitors.models import Monitor
from app.modules.monitors.schemas import MonitorCreate, MonitorUpdate


def create_monitor(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID, data: MonitorCreate
) -> Monitor:
    monitor = Monitor(
        org_id=org_id, created_by=user_id, next_check_at=utcnow(), **data.model_dump()
    )
    db.add(monitor)
    db.commit()
    db.refresh(monitor)
    return monitor


def list_monitors(
    db: Session,
    org_id: uuid.UUID,
    params: PageParams,
    status: str | None = None,
    q: str | None = None,
) -> dict:
    stmt = select(Monitor).where(Monitor.org_id == org_id)
    if status:
        stmt = stmt.where(Monitor.current_status == status)
    if q:
        # Search by name or URL. The value is passed as a parameter, never pasted into SQL.
        pattern = f"%{q}%"
        stmt = stmt.where(Monitor.name.ilike(pattern) | Monitor.url.ilike(pattern))
    return paginate(db, stmt, Monitor.id, params)


def get_monitor(db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID) -> Monitor:
    monitor = db.scalar(select(Monitor).where(Monitor.id == monitor_id, Monitor.org_id == org_id))
    if monitor is None:
        raise NotFoundError("Monitor not found.")
    return monitor


def update_monitor(
    db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID, data: MonitorUpdate
) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    changes = data.model_dump(exclude_unset=True)
    # request_headers may be set to null on purpose (to clear them); other fields may not.
    for field, value in changes.items():
        if value is not None or field == "request_headers":
            setattr(monitor, field, value)
    db.commit()
    db.refresh(monitor)
    return monitor


def delete_monitor(db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID) -> None:
    db.delete(get_monitor(db, org_id, monitor_id))
    db.commit()


def pause_monitor(db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    monitor.is_active = False
    monitor.current_status = "paused"
    db.commit()
    db.refresh(monitor)
    return monitor


def resume_monitor(db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    monitor.is_active = True
    monitor.current_status = "pending"
    monitor.consecutive_failures = 0
    monitor.next_check_at = utcnow()
    db.commit()
    db.refresh(monitor)
    return monitor
