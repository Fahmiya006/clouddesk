"""Buffer: holds metric points in memory until they are sent.

If the API is down, points pile up here and are sent later. The buffer has a maximum
size; when it is full the *oldest* points are dropped, so memory use stays bounded even
during a long outage.

Each batch gets a batch_id when it is first taken out. If sending fails, the same batch
(same id) is retried, so the server can ignore duplicates (idempotency, API_DESIGN 1.4).
"""

from __future__ import annotations

import uuid
from collections import deque
from dataclasses import dataclass, field


@dataclass
class Batch:
    points: list[dict]
    batch_id: str = field(default_factory=lambda: f"b-{uuid.uuid4()}")


class MetricBuffer:
    def __init__(self, max_points: int):
        self._points: deque[dict] = deque(maxlen=max_points)
        self._pending: Batch | None = None  # batch currently being sent / retried
        self.dropped = 0  # how many points were thrown away because the buffer was full

    def add(self, point: dict) -> None:
        if len(self._points) == self._points.maxlen:
            self.dropped += 1
        self._points.append(point)

    def __len__(self) -> int:
        return len(self._points) + (len(self._pending.points) if self._pending else 0)

    def next_batch(self, size: int) -> Batch | None:
        """Return the batch to send next (the unsent pending one first)."""
        if self._pending is None and self._points:
            take = min(size, len(self._points))
            self._pending = Batch([self._points.popleft() for _ in range(take)])
        return self._pending

    def mark_sent(self) -> None:
        """Call after the server accepted (or permanently rejected) the pending batch."""
        self._pending = None
