"""Shapes for log records."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel

from app.core.schemas import ORMModel

Level = Literal["debug", "info", "warning", "error", "critical"]
Source = Literal["uptime", "agent", "alerts", "incidents", "system"]


class LogRecordOut(ORMModel):
    id: int
    created_at: datetime
    level: str
    source: str
    message: str
    context: dict[str, Any] | None
    server_id: uuid.UUID | None
    monitor_id: uuid.UUID | None


class LogPage(BaseModel):
    items: list[LogRecordOut]
    next_cursor: str | None
    has_more: bool
