"""The in-process scheduler (RUN_JOBS_IN_API) runs jobs on their intervals."""

from datetime import UTC, datetime

from app.workers.in_process import JobScheduler


def make(calls, fail=False):
    def job():
        calls.append(1)
        if fail:
            raise RuntimeError("boom")

    return job


def test_jobs_run_on_their_intervals_and_cleanup_once_a_day():
    a, b, cleanup = [], [], []
    s = JobScheduler({"a": (30.0, make(a)), "b": (60.0, make(b))}, make(cleanup))
    night = datetime(2026, 1, 1, 3, 30, tzinfo=UTC)

    assert s.run_due(0, night) == ["a", "b", "cleanup_old_data"]
    assert s.run_due(10, night) == []
    assert s.run_due(30, night) == ["a"]
    assert s.run_due(60, night) == ["a", "b"]
    assert len(cleanup) == 1
    assert s.run_due(100, datetime(2026, 1, 2, 2, 0, tzinfo=UTC)) == ["a"]  # before 03:00
    assert s.run_due(130, datetime(2026, 1, 2, 3, 0, tzinfo=UTC)) == ["a", "b", "cleanup_old_data"]


def test_a_failing_job_does_not_stop_the_others():
    a, b = [], []
    s = JobScheduler({"a": (30.0, make(a, fail=True)), "b": (30.0, make(b))}, make([]))
    s.run_due(0, datetime(2026, 1, 1, 1, 0, tzinfo=UTC))
    assert a == [1] and b == [1]
