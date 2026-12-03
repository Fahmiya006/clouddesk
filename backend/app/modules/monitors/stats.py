"""Uptime percentages and response-time history, computed in PostgreSQL.

Doing the maths in SQL (COUNT, AVG, date_bin) means we send the browser ~100
summary points instead of thousands of raw rows.
"""

import uuid
from datetime import timedelta

from sqlalchemy import Integer, cast, func, literal, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.monitors.models import CheckResult

# range name -> (how far back, bucket size)
RANGES = {
    "1h": (timedelta(hours=1), timedelta(minutes=1)),
    "24h": (timedelta(hours=24), timedelta(minutes=15)),
    "7d": (timedelta(days=7), timedelta(hours=2)),
    "30d": (timedelta(days=30), timedelta(hours=12)),
}


def uptime_percent(db: Session, monitor_id: uuid.UUID, period: timedelta) -> float | None:
    """Share of successful checks in the period, as a percentage. None = no checks yet."""
    total, up = db.execute(
        select(func.count(), func.count().filter(CheckResult.is_up)).where(
            CheckResult.monitor_id == monitor_id, CheckResult.checked_at >= utcnow() - period
        )
    ).one()
    if total == 0:
        return None
    return round(up * 100 / total, 3)


def uptime_summary(db: Session, monitor_id: uuid.UUID) -> dict:
    return {
        "uptime_24h": uptime_percent(db, monitor_id, timedelta(hours=24)),
        "uptime_7d": uptime_percent(db, monitor_id, timedelta(days=7)),
        "uptime_30d": uptime_percent(db, monitor_id, timedelta(days=30)),
    }


def response_time_series(db: Session, monitor_id: uuid.UUID, range_name: str) -> dict:
    period, bucket = RANGES[range_name]
    since = utcnow() - period
    # date_bin rounds each timestamp down to the start of its bucket.
    bucket_start = func.date_bin(literal(bucket), CheckResult.checked_at, literal(since))
    rows = db.execute(
        select(
            bucket_start.label("bucket"),
            func.avg(CheckResult.response_time_ms).label("avg_ms"),
            func.count().label("checks"),
            func.sum(cast(~CheckResult.is_up, Integer)).label("failures"),
        )
        .where(CheckResult.monitor_id == monitor_id, CheckResult.checked_at >= since)
        .group_by("bucket")
        .order_by("bucket")
    ).all()
    return {
        "range": range_name,
        "bucket_seconds": int(bucket.total_seconds()),
        "points": [
            {
                "t": row.bucket,  # (row.t is reserved by SQLAlchemy)
                "avg_response_ms": round(row.avg_ms, 1) if row.avg_ms is not None else None,
                "checks": row.checks,
                "failures": row.failures,
            }
            for row in rows
        ],
    }
