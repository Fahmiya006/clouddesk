"""Agent loop: collect -> buffer -> send, every `interval_seconds`, until stopped.

One cycle:
  1. collect a metric point and put it in the buffer
  2. send a heartbeat (host info) if it is due
  3. send buffered points in batches (oldest first)
  4. sleep until the next cycle (wakes early on shutdown)
"""

from __future__ import annotations

import logging
import threading
import time

from .buffer import MetricBuffer
from .collector import MetricsCollector, host_info
from .config import MAX_BATCH_POINTS, Config
from .sender import ApiSender, AuthError, RejectedError, RetryLaterError

log = logging.getLogger("clouddesk_agent")

# The API allows 10 requests/min per key, so don't fire off a huge backlog in one go.
MAX_BATCHES_PER_CYCLE = 4


class Agent:
    def __init__(self, config: Config, collector: MetricsCollector, sender: ApiSender,
                 stop: threading.Event | None = None):
        self.config = config
        self.collector = collector
        self.sender = sender
        self.stop = stop or threading.Event()
        self.buffer = MetricBuffer(config.max_buffer_points)
        self._next_heartbeat = 0.0  # 0 = send one straight away on start

    def run(self) -> None:
        """Run until self.stop is set. Raises AuthError if the key is refused."""
        log.info("agent started", extra={"fields": {"api_url": self.config.api_url,
                                                    "interval_s": self.config.interval_seconds}})
        # CPU % and network rates are measured between two readings, so give the
        # collector a few seconds before the first point instead of sending zeros.
        self.stop.wait(min(5.0, self.config.interval_seconds))
        while not self.stop.is_set():
            started = time.monotonic()
            self.run_once()
            elapsed = time.monotonic() - started
            self.stop.wait(max(0.0, self.config.interval_seconds - elapsed))
        log.info("agent stopped", extra={"fields": {"unsent_points": len(self.buffer)}})

    def run_once(self) -> None:
        self._collect()
        self._heartbeat_if_due()
        self._flush()

    def _collect(self) -> None:
        try:
            point = self.collector.collect()
        except Exception:  # a broken reading must not kill the agent
            log.exception("metric collection failed")
            return
        dropped_before = self.buffer.dropped
        self.buffer.add(point)
        if self.buffer.dropped > dropped_before:
            log.warning("buffer full, dropped oldest point",
                        extra={"fields": {"dropped_total": self.buffer.dropped}})
        log.debug("collected", extra={"fields": point})

    def _heartbeat_if_due(self) -> None:
        if time.monotonic() < self._next_heartbeat:
            return
        try:
            self.sender.send_heartbeat(host_info())
            self._next_heartbeat = time.monotonic() + self.config.heartbeat_seconds
            log.info("heartbeat sent")
        except (RetryLaterError, RejectedError) as exc:
            log.warning("heartbeat not sent", extra={"fields": {"reason": str(exc)}})

    def _flush(self) -> None:
        for _ in range(MAX_BATCHES_PER_CYCLE):
            batch = self.buffer.next_batch(MAX_BATCH_POINTS)
            if batch is None:
                return
            try:
                result = self.sender.send_metrics(batch.batch_id, batch.points)
            except RetryLaterError as exc:
                log.warning("metrics kept for later", extra={"fields": {
                    "reason": str(exc), "buffered_points": len(self.buffer)}})
                return  # keep the batch; try again next cycle
            except RejectedError as exc:
                log.error("metrics batch rejected, dropping it", extra={"fields": {
                    "reason": str(exc), "batch_id": batch.batch_id, "points": len(batch.points)}})
            else:
                log.info("metrics sent", extra={"fields": {
                    "batch_id": batch.batch_id, "points": len(batch.points),
                    "accepted": result.get("accepted")}})
            self.buffer.mark_sent()


def build_agent(config: Config, stop: threading.Event) -> Agent:
    sender = ApiSender(config, sleep=stop.wait)  # retries wake early on shutdown
    return Agent(config, MetricsCollector(config.disk_path), sender, stop)


__all__ = ["Agent", "AuthError", "build_agent"]
