"""Shapes for alert rules and alerts."""

import uuid
from datetime import datetime
from typing import Annotated, Literal, Self

from pydantic import AwareDatetime, BaseModel, Field, StringConstraints, model_validator

from app.core.schemas import ORMModel
from app.modules.alerts.models import MONITOR_METRICS, SERVER_METRICS, THRESHOLD_METRICS

RuleName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Metric = Literal[
    "cpu_percent",
    "memory_percent",
    "disk_percent",
    "server_offline",
    "status_down",
    "response_time_ms",
]
Operator = Literal["gt", "gte", "lt", "lte"]
Aggregation = Literal["avg", "max", "min", "last"]
Severity = Literal["info", "warning", "critical"]
Window = Annotated[int, Field(ge=60, le=86400)]
ForDuration = Annotated[int, Field(ge=0, le=86400)]


def _check_threshold(metric: str, threshold: float | None) -> None:
    if metric in THRESHOLD_METRICS and threshold is None:
        raise ValueError(f"A threshold is required for {metric}.")
    if metric.endswith("_percent") and threshold is not None and not 0 <= threshold <= 100:
        raise ValueError("Percentage thresholds must be between 0 and 100.")


class AlertRuleCreate(BaseModel):
    name: RuleName
    target_type: Literal["monitor", "server"]
    monitor_id: uuid.UUID | None = None
    server_id: uuid.UUID | None = None
    metric: Metric
    operator: Operator = "gt"
    threshold: float | None = None
    aggregation: Aggregation = "avg"
    window_seconds: Window = 300
    for_seconds: ForDuration = 0
    severity: Severity = "warning"
    is_enabled: bool = True

    @model_validator(mode="after")
    def check_target_and_metric(self) -> Self:
        if self.target_type == "server":
            if self.server_id is None or self.monitor_id is not None:
                raise ValueError("Server rules need server_id (and no monitor_id).")
            if self.metric not in SERVER_METRICS:
                raise ValueError(f"Server rules can use: {', '.join(SERVER_METRICS)}.")
        else:
            if self.monitor_id is None or self.server_id is not None:
                raise ValueError("Monitor rules need monitor_id (and no server_id).")
            if self.metric not in MONITOR_METRICS:
                raise ValueError(f"Monitor rules can use: {', '.join(MONITOR_METRICS)}.")
        _check_threshold(self.metric, self.threshold)
        return self


class AlertRuleUpdate(BaseModel):
    """PATCH: target and metric can't change; create a new rule for that."""

    name: RuleName | None = None
    operator: Operator | None = None
    threshold: float | None = None
    aggregation: Aggregation | None = None
    window_seconds: Window | None = None
    for_seconds: ForDuration | None = None
    severity: Severity | None = None
    is_enabled: bool | None = None


class MuteRequest(BaseModel):
    until: AwareDatetime


class AlertRuleOut(ORMModel):
    id: uuid.UUID
    name: str
    target_type: str
    monitor_id: uuid.UUID | None
    server_id: uuid.UUID | None
    metric: str
    operator: str
    threshold: float | None
    aggregation: str
    window_seconds: int
    for_seconds: int
    severity: str
    is_enabled: bool
    muted_until: datetime | None
    state: str
    state_changed_at: datetime | None
    last_evaluated_at: datetime | None
    last_value: float | None
    created_at: datetime
    updated_at: datetime


class AlertOut(ORMModel):
    id: uuid.UUID
    rule_id: uuid.UUID
    incident_id: uuid.UUID | None
    status: str
    severity: str
    triggered_value: float | None
    message: str
    started_at: datetime
    resolved_at: datetime | None
