"""Data retention: delete old high-volume rows so the database stays small and fast.
(DATABASE_DESIGN.md section 5.)"""

from datetime import timedelta

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.logs import service as logs
from app.modules.monitors.models import CheckResult
from app.modules.servers.models import IngestBatch, MetricPoint

METRICS_RETENTION = timedelta(days=7)
CHECKS_RETENTION = timedelta(days=30)
BATCH_SIZE = 10_000


def _delete_in_batches(db: Session, model, time_column, older_than) -> int:
    """Delete in chunks so one huge DELETE never locks the table for long."""
    total = 0
    while True:
        ids = select(model.id).where(time_column < older_than).limit(BATCH_SIZE)
        deleted = db.execute(delete(model).where(model.id.in_(ids))).rowcount
        db.commit()
        total += deleted
        if deleted < BATCH_SIZE:
            return total


def run_cleanup(db: Session) -> dict:
    now = utcnow()
    result = {
        "metric_points": _delete_in_batches(
            db, MetricPoint, MetricPoint.recorded_at, now - METRICS_RETENTION
        ),
        "check_results": _delete_in_batches(
            db, CheckResult, CheckResult.checked_at, now - CHECKS_RETENTION
        ),
        "log_records": logs.delete_old(db, now),
    }
    db.execute(delete(IngestBatch).where(IngestBatch.received_at < now - METRICS_RETENTION))
    db.commit()
    return result
