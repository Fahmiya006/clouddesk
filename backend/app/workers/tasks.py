"""Background tasks. Each task is small and calls a service function, so the
logic lives in one place and can be tested without Celery."""

import logging
import smtplib
import uuid

import app.models  # noqa: F401  (registers all tables)
from app.core.database import SessionLocal
from app.modules.alerts import evaluator
from app.modules.analytics import cleanup
from app.modules.monitors import checker
from app.modules.notifications import service as notifications
from app.workers.celery_app import celery_app

logger = logging.getLogger(__name__)


def queue_notification(alert_id: uuid.UUID, event: str) -> None:
    """Plugged into the evaluator: emails are sent by a separate, retryable task."""
    send_alert_notification.delay(str(alert_id), event)


# --- Uptime checks ------------------------------------------------------------------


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
        result = checker.run_check(db, uuid.UUID(monitor_id))
        if result is not None and result[0] != result[1]:
            # Status changed (e.g. up -> down): evaluate this monitor's rules right away
            # instead of waiting for the next 30-second round.
            evaluator.evaluate_rules(db, queue_notification, monitor_id=uuid.UUID(monitor_id))


# --- Alerts ---------------------------------------------------------------------------


@celery_app.task
def evaluate_alert_rules() -> int:
    """Runs every 30 s: move every rule's state machine forward."""
    with SessionLocal() as db:
        return evaluator.evaluate_rules(db, queue_notification)


@celery_app.task
def mark_offline_servers() -> int:
    """Runs every 60 s: servers silent for 3+ minutes become 'offline'."""
    with SessionLocal() as db:
        return evaluator.mark_offline_servers(db)


@celery_app.task(
    bind=True,
    autoretry_for=(smtplib.SMTPException, OSError),
    retry_backoff=10,  # wait 10 s, then 20 s, then 40 s ... between attempts
    max_retries=3,
)
def send_alert_notification(self, alert_id: str, event: str) -> bool:
    with SessionLocal() as db:
        return notifications.send_alert_notification(db, uuid.UUID(alert_id), event)


# --- Housekeeping -----------------------------------------------------------------------


@celery_app.task
def cleanup_old_data() -> dict:
    """Runs nightly: deletes metrics > 7 days, checks > 30 days, logs > 30 days."""
    with SessionLocal() as db:
        result = cleanup.run_cleanup(db)
    logger.info("Cleanup finished: %s", result)
    return result
