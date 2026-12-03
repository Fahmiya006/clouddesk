"""Shapes of the analytics responses (also used to generate frontend types)."""

import uuid
from datetime import datetime

from pydantic import BaseModel, Field


class SeriesPoint(BaseModel):
    t: datetime
    v: float | None


class MetricSeries(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime
    bucket_seconds: int
    series: dict[str, list[SeriesPoint]]

    model_config = {"populate_by_name": True}


class ServerReportRow(BaseModel):
    server_id: uuid.UUID
    server_name: str
    tags: list[str]
    status: str
    samples: int
    cpu_percent_avg: float | None
    cpu_percent_max: float | None
    cpu_percent_p95: float | None
    memory_percent_avg: float | None
    memory_percent_max: float | None
    memory_percent_p95: float | None
    disk_percent_avg: float | None
    disk_percent_max: float | None
    disk_percent_p95: float | None
    load_1m_avg: float | None
    load_1m_max: float | None
    load_1m_p95: float | None
    net_in_bytes_per_sec_avg: float | None
    net_in_bytes_per_sec_max: float | None
    net_in_bytes_per_sec_p95: float | None
    net_out_bytes_per_sec_avg: float | None
    net_out_bytes_per_sec_max: float | None
    net_out_bytes_per_sec_p95: float | None


class InfrastructureReport(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime
    items: list[ServerReportRow]
    next_cursor: str | None
    has_more: bool

    model_config = {"populate_by_name": True}


class UptimeReportRow(BaseModel):
    monitor_id: uuid.UUID
    monitor_name: str
    url: str
    current_status: str
    checks: int
    failures: int
    uptime_percent: float | None
    avg_response_ms: float | None
    p95_response_ms: float | None
    max_response_ms: int | None


class UptimeReport(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime
    items: list[UptimeReportRow]
    next_cursor: str | None
    has_more: bool

    model_config = {"populate_by_name": True}


class TargetCount(BaseModel):
    name: str | None
    incidents: int


class DayCount(BaseModel):
    day: datetime
    incidents: int


class IncidentReport(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime
    total: int
    by_status: dict[str, int]
    by_severity: dict[str, int]
    mean_time_to_acknowledge_seconds: float | None
    mean_time_to_resolve_seconds: float | None
    top_targets: list[TargetCount]
    per_day: list[DayCount]
    alerts_by_severity: dict[str, int]

    model_config = {"populate_by_name": True}


class Overview(BaseModel):
    monitors: dict[str, int]
    servers: dict[str, int]
    open_incidents: int
    firing_alerts: int
    uptime_24h_percent: float | None
