"""Shapes of the predictive insights response."""

import uuid
from datetime import datetime

from pydantic import BaseModel


class SpikeOut(BaseModel):
    server_id: uuid.UUID
    server_name: str
    metric: str  # cpu_percent | memory_percent
    start: datetime
    end: datetime
    peak: float
    baseline: float
    score: float


class DiskForecastOut(BaseModel):
    server_id: uuid.UUID
    server_name: str
    status: str  # full | critical | warning | ok | stable | insufficient_data
    current_percent: float | None
    growth_per_day: float | None
    hits_threshold_at: datetime | None
    hours_left: float | None
    confidence: float | None
    samples: int


class PredictiveInsights(BaseModel):
    generated_at: datetime
    method: str
    anomaly_window_hours: int
    forecast_window_days: int
    threshold_percent: float
    servers_analyzed: int
    spikes: list[SpikeOut]
    disk_forecasts: list[DiskForecastOut]
