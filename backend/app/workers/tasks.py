"""Background tasks. Each task is small and calls a service function, so the
logic lives in one place and can be tested without Celery."""

import logging
import uuid

import app.models  # noqa: F401  (registers all tables)
from app.core.database import SessionLocal
from app.modules.monitors import checker
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


@celery_app.task
def dispatch_due_checks() -> int:
    """Runs every 30 s (Celery Beat): queue a check for each monitor that is due."""
    with SessionLocal() as db:
        monitor_ids = checker.claim_due_monitors(db)
    for monitor_id in monitor_ids:
        run_monitor_check.delay(str(monitor_id))
    if monitor_ids:
        logger.info("Queued %d monitor checks", len(monitor_ids))
    return len(monitor_ids)


@celery_app.task
def run_monitor_check(monitor_id: str) -> None:
    with SessionLocal() as db:
        checker.run_check(db, uuid.UUID(monitor_id))
