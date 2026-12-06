"""Background jobs on a thread inside the API, for free hosting without workers.

Turned on with RUN_JOBS_IN_API=true. It replaces Celery beat + worker: every few
seconds it runs the same tasks on the same schedule as celery_app.beat_schedule, and
Celery runs any ".delay()" call inline (task_always_eager). Run ONE API worker
(WEB_CONCURRENCY=1) with this on, otherwise every worker would run the jobs.

When the API sleeps (e.g. Render's free plan after 15 idle minutes) the jobs pause
too, and continue when the next visitor wakes it up.
"""

import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime

logger = logging.getLogger(__name__)

TICK_SECONDS = 5
CLEANUP_HOUR_UTC = 3


class JobScheduler:
    """Runs each job when its interval has passed; the nightly cleanup once a day."""

    def __init__(
        self, jobs: dict[str, tuple[float, Callable[[], object]]], cleanup: Callable[[], object]
    ):
        self.jobs = jobs  # name -> (interval seconds, function)
        self.cleanup = cleanup
        self.last_run: dict[str, float] = {}
        self.last_cleanup_day: str | None = None

    def run_due(self, now_monotonic: float, now_utc: datetime) -> list[str]:
        """Run every job that is due. Returns the names that ran (for tests and logs)."""
        ran = []
        for name, (interval, func) in self.jobs.items():
            last = self.last_run.get(name)
            if last is None or now_monotonic - last >= interval:
                self.last_run[name] = now_monotonic
                self._run(name, func)
                ran.append(name)
        today = now_utc.date().isoformat()
        if now_utc.hour >= CLEANUP_HOUR_UTC and self.last_cleanup_day != today:
            self.last_cleanup_day = today
            self._run("cleanup_old_data", self.cleanup)
            ran.append("cleanup_old_data")
        return ran

    @staticmethod
    def _run(name: str, func: Callable[[], object]) -> None:
        try:
            func()
        except Exception:  # one failing job must not stop the others
            logger.exception("Background job %s failed", name)


def _default_scheduler() -> JobScheduler:
    from app.workers import tasks

    return JobScheduler(
        jobs={
            "dispatch_due_checks": (30.0, tasks.dispatch_due_checks),
            "evaluate_alert_rules": (30.0, tasks.evaluate_alert_rules),
            "mark_offline_servers": (60.0, tasks.mark_offline_servers),
        },
        cleanup=tasks.cleanup_old_data,
    )


def start(stop: threading.Event) -> threading.Thread:
    """Start the scheduler thread. Set `stop` to end it."""

    def loop() -> None:
        scheduler = _default_scheduler()
        logger.info("Background jobs running inside the API (RUN_JOBS_IN_API=true)")
        while not stop.is_set():
            scheduler.run_due(time.monotonic(), datetime.now(UTC))
            stop.wait(TICK_SECONDS)

    thread = threading.Thread(target=loop, name="clouddesk-jobs", daemon=True)
    thread.start()
    return thread
