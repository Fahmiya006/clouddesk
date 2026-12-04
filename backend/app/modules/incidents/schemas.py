"""Shapes for incidents."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field

from app.core.schemas import ORMModel
from app.modules.alerts.schemas import AlertOut


class IncidentOut(ORMModel):
    id: uuid.UUID
    number: int
    title: str
    status: str
    severity: str
    monitor_id: uuid.UUID | None
    server_id: uuid.UUID | None
    acknowledged_by: uuid.UUID | None
    acknowledged_at: datetime | None
    resolved_by: uuid.UUID | None
    resolved_at: datetime | None
    created_at: datetime
    updated_at: datetime


class IncidentDetail(IncidentOut):
    alerts: list[AlertOut]
    # The earliest alert: the probable root cause when several alerts were grouped.
    trigger_alert_id: uuid.UUID | None = None


class IncidentEventOut(ORMModel):
    id: int
    type: str
    actor_user_id: uuid.UUID | None
    alert_id: uuid.UUID | None
    body: str | None
    created_at: datetime


class ResolveRequest(BaseModel):
    note: Annotated[str, Field(max_length=2000)] | None = None
