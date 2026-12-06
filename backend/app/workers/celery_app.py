"""Celery: runs background jobs taken from a queue in Redis.

- The WORKER process executes tasks (e.g. "check monitor X").
- The BEAT process is an alarm clock that queues scheduled tasks
  (e.g. "every 30 seconds, find monitors that are due").

Start them (Docker Compose does this for you):
    celery -A app.workers.celery_app worker --loglevel=INFO
    celery -A app.workers.celery_app beat --loglevel=INFO
"""

import logging
import ssl

from celery import Celery
from celery.schedules import crontab
from celery.signals import setup_logging as celery_setup_logging

from app.core.config import get_settings
from app.core.logging import setup_logging

logger = logging.getLogger(__name__)
settings = get_settings()

# Background jobs need a real Redis shared with the worker and beat processes. With
# REDIS_URL empty (API-only local dev) we use Celery's in-process "memory://" broker so
# the code still imports and runs; queued jobs then simply stay in that process.
broker_url = settings.redis_url.strip() or "memory://"
if not settings.redis_url.strip() and not settings.run_jobs_in_api:
    logger.warning("REDIS_URL is empty: background jobs (uptime checks, alerts) won't run")

celery_app = Celery("clouddesk", broker=broker_url, include=["app.workers.tasks"])
if broker_url.startswith("rediss://"):
    # TLS Redis such as Upstash: verify the server certificate.
    celery_app.conf.broker_use_ssl = {"ssl_cert_reqs": ssl.CERT_REQUIRED}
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


if settings.run_jobs_in_api:
    # No worker process: ".delay()" runs the task right away in the calling thread
    # (the in-process scheduler, see app/workers/in_process.py). Errors are logged by
    # the scheduler instead of being raised into it.
    celery_app.conf.task_always_eager = True
    celery_app.conf.task_eager_propagates = False


@celery_setup_logging.connect
def _configure_logging(**kwargs) -> None:
    """Use our log format in workers too, instead of Celery's default."""
    setup_logging(settings.log_level, settings.log_format)
