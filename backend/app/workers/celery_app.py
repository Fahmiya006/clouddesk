"""Celery: runs background jobs taken from a queue in Redis.

- The WORKER process executes tasks (e.g. "check monitor X").
- The BEAT process is an alarm clock that queues scheduled tasks
  (e.g. "every 30 seconds, find monitors that are due").

Start them (Docker Compose does this for you):
    celery -A app.workers.celery_app worker --loglevel=INFO
    celery -A app.workers.celery_app beat --loglevel=INFO
"""

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging as celery_setup_logging

from app.core.config import get_settings
from app.core.logging import setup_logging

settings = get_settings()

celery_app = Celery("clouddesk", broker=settings.redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    timezone="UTC",
    task_acks_late=True,  # a task is removed from the queue only after it finishes
    worker_prefetch_multiplier=1,  # take one task at a time (fair for slow HTTP checks)
    task_ignore_result=True,  # we store results in PostgreSQL, not in Celery
    broker_connection_retry_on_startup=True,
    beat_schedule={
        "dispatch-due-checks": {
            "task": "app.workers.tasks.dispatch_due_checks",
            "schedule": 30.0,
        },
        "evaluate-alert-rules": {
            "task": "app.workers.tasks.evaluate_alert_rules",
            "schedule": 30.0,
        },
        "mark-offline-servers": {
            "task": "app.workers.tasks.mark_offline_servers",
            "schedule": 60.0,
        },
        "cleanup-old-data": {
            "task": "app.workers.tasks.cleanup_old_data",
            "schedule": crontab(hour=3, minute=0),  # every night at 03:00 UTC
        },
    },
)


@celery_setup_logging.connect
def _configure_logging(**kwargs) -> None:
    """Use our log format in workers too, instead of Celery's default."""
    setup_logging(settings.log_level, settings.log_format)
