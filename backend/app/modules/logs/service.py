"""Writing and searching activity logs. Everything is redacted BEFORE it is stored."""

import uuid
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.core.redaction import redact, redact_text
from app.modules.logs.models import LEVELS, LogRecord

RETENTION = timedelta(days=30)


def write(
    db: Session,
    org_id: uuid.UUID,
    level: str,
    source: str,
    message: str,
    *,
    server_id: uuid.UUID | None = None,
    monitor_id: uuid.UUID | None = None,
    **context: Any,
) -> None:
    """Add a log record (the caller commits, together with the change it describes)."""
    db.add(
        LogRecord(
            org_id=org_id,
            created_at=utcnow(),
            level=level,
            level_no=LEVELS[level],
            source=source,
            message=redact_text(message)[:2000],
            context=redact({k: _jsonable(v) for k, v in context.items()}) or None,
            server_id=server_id,
            monitor_id=monitor_id,
        )
    )


def _jsonable(value: Any) -> Any:
    if isinstance(value, uuid.UUID | datetime):
        return str(value)
    return value


def search(
    db: Session,
    org_id: uuid.UUID,
    *,
    limit: int,
    cursor: int | None = None,
    min_level: str | None = None,
    source: str | None = None,
    q: str | None = None,
    start: datetime | None = None,
    end: datetime | None = None,
    server_id: uuid.UUID | None = None,
    monitor_id: uuid.UUID | None = None,
) -> dict:
    """Newest first. Every filter is optional; org_id is always applied."""
    stmt = select(LogRecord).where(LogRecord.org_id == org_id)
    if cursor is not None:
        stmt = stmt.where(LogRecord.id < cursor)
    if min_level:
        stmt = stmt.where(LogRecord.level_no >= LEVELS[min_level])
    if source:
        stmt = stmt.where(LogRecord.source == source)
    if q:
        # Escape % and _ so the user's text is matched literally.
        escaped = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        stmt = stmt.where(LogRecord.message.ilike(f"%{escaped}%", escape="\\"))
    if start:
        stmt = stmt.where(LogRecord.created_at >= start)
    if end:
        stmt = stmt.where(LogRecord.created_at < end)
    if server_id:
        stmt = stmt.where(LogRecord.server_id == server_id)
    if monitor_id:
        stmt = stmt.where(LogRecord.monitor_id == monitor_id)
    rows = list(db.scalars(stmt.order_by(LogRecord.id.desc()).limit(limit + 1)))
    has_more = len(rows) > limit
    items = rows[:limit]
    return {
        "items": items,
        "next_cursor": str(items[-1].id) if has_more else None,
        "has_more": has_more,
    }


def delete_old(db: Session, now: datetime | None = None) -> int:
    now = now or utcnow()
    result = db.execute(delete(LogRecord).where(LogRecord.created_at < now - RETENTION))
    db.commit()
    return result.rowcount
