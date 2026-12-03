"""Monitor logic. Every query filters by org_id (tenant isolation)."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.models import utcnow
from app.core.pagination import PageParams, paginate
from app.modules.alerts import service as alert_service
from app.modules.audit import service as audit
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.monitors.schemas import MASK, MonitorCreate, MonitorUpdate
from app.modules.monitors.url_safety import validate_monitor_url


def _check_dns(url: str) -> None:
    """Second SSRF check: the host name must not point to a private address."""
    try:
        validate_monitor_url(url, resolve=True)
    except ValueError as exc:
        raise ValidationAppError(
            "Request validation failed.", [{"field": "body.url", "issue": str(exc)}]
        ) from exc


def create_monitor(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID, data: MonitorCreate
) -> Monitor:
    _check_dns(data.url)
    monitor = Monitor(
        org_id=org_id, created_by=user_id, next_check_at=utcnow(), **data.model_dump()
    )
    db.add(monitor)
    db.flush()
    alert_service.create_default_rule(db, org_id, user_id, monitor=monitor)
    audit.record(
        db, org_id, "monitor.created", "monitor", monitor.id, user_id, {"name": monitor.name}
    )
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
    db: Session,
    org_id: uuid.UUID,
    monitor_id: uuid.UUID,
    data: MonitorUpdate,
    user_id: uuid.UUID | None = None,
) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    changes = data.model_dump(exclude_unset=True)
    if changes.get("url"):
        _check_dns(changes["url"])
    if changes.get("request_headers"):
        # The API shows header values as "********". If a client sends that mask
        # back unchanged, keep the real stored value instead of overwriting it.
        old = monitor.request_headers or {}
        changes["request_headers"] = {
            name: old.get(name, value) if value == MASK else value
            for name, value in changes["request_headers"].items()
            if value != MASK or name in old
        }
    # request_headers may be set to null on purpose (to clear them); other fields may not.
    for field, value in changes.items():
        if value is not None or field == "request_headers":
            setattr(monitor, field, value)
    details = {"changed": sorted(changes)}
    if "request_headers" in changes:
        # Record WHICH headers changed, never their (secret) values.
        details["header_names"] = sorted(changes["request_headers"] or {})
    audit.record(db, org_id, "monitor.updated", "monitor", monitor.id, user_id, details)
    db.commit()
    db.refresh(monitor)
    return monitor


def delete_monitor(
    db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> None:
    monitor = get_monitor(db, org_id, monitor_id)
    audit.record(
        db, org_id, "monitor.deleted", "monitor", monitor.id, user_id, {"name": monitor.name}
    )
    db.delete(monitor)
    db.commit()


def pause_monitor(
    db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    monitor.is_active = False
    monitor.current_status = "paused"
    audit.record(db, org_id, "monitor.paused", "monitor", monitor.id, user_id)
    db.commit()
    db.refresh(monitor)
    return monitor


def resume_monitor(
    db: Session, org_id: uuid.UUID, monitor_id: uuid.UUID, user_id: uuid.UUID | None = None
) -> Monitor:
    monitor = get_monitor(db, org_id, monitor_id)
    audit.record(db, org_id, "monitor.resumed", "monitor", monitor.id, user_id)
    monitor.is_active = True
    monitor.current_status = "pending"
    monitor.consecutive_failures = 0
    monitor.next_check_at = utcnow()
    db.commit()
    db.refresh(monitor)
    return monitor


def list_check_results(
    db: Session,
    org_id: uuid.UUID,
    monitor_id: uuid.UUID,
    limit: int,
    cursor: int | None,
    start: datetime | None,
    end: datetime | None,
) -> dict:
    """Newest results first. The cursor is the last result id of the previous page."""
    get_monitor(db, org_id, monitor_id)  # 404 if the monitor isn't in this org
    stmt = select(CheckResult).where(CheckResult.monitor_id == monitor_id)
    if cursor is not None:
        stmt = stmt.where(CheckResult.id < cursor)
    if start is not None:
        stmt = stmt.where(CheckResult.checked_at >= start)
    if end is not None:
        stmt = stmt.where(CheckResult.checked_at < end)
    rows = list(db.scalars(stmt.order_by(CheckResult.id.desc()).limit(limit + 1)))
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": items,
        "next_cursor": str(items[-1].id) if has_more else None,
        "has_more": has_more,
    }
