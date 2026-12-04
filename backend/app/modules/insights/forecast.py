"""Predict when a disk fills up, with a straight-line fit (linear regression).

Idea: put time on the x-axis and disk % on the y-axis, draw the straight line that
best fits the points, then follow the line forward until it reaches 95%.

    disk% = start + growth_per_hour * hours

R² (0 to 1) says how well the line fits: near 1 = disk grows steadily, so the
prediction is trustworthy; near 0 = usage jumps around, so treat it as a rough guess.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

import numpy as np
import pandas as pd
from sklearn.linear_model import LinearRegression

Status = Literal["full", "critical", "warning", "ok", "stable", "insufficient_data"]

THRESHOLD = 95.0
MIN_POINTS = 6
MIN_SPAN = timedelta(hours=2)  # a line through a few minutes of data says nothing
STABLE_GROWTH_PER_DAY = 0.05  # less than this = not really growing
HORIZON = timedelta(days=365)  # further out than a year = "not any time soon"


@dataclass
class DiskForecast:
    status: Status
    current_percent: float | None = None
    growth_per_day: float | None = None  # percentage points per day
    hits_threshold_at: datetime | None = None
    hours_left: float | None = None
    confidence: float | None = None  # R² of the fit, 0..1
    samples: int = 0


def classify(hours_left: float) -> Status:
    if hours_left <= 24:
        return "critical"
    if hours_left <= 24 * 7:
        return "warning"
    return "ok"


def forecast_disk(frame: pd.DataFrame, now: datetime, threshold: float = THRESHOLD) -> DiskForecast:
    """`frame` has columns 't' (datetime) and 'disk_percent'."""
    data = frame[["t", "disk_percent"]].dropna().sort_values("t")
    samples = len(data)
    if samples < MIN_POINTS or data["t"].iloc[-1] - data["t"].iloc[0] < MIN_SPAN:
        return DiskForecast(status="insufficient_data", samples=samples)

    origin = data["t"].iloc[0]
    hours = ((data["t"] - origin).dt.total_seconds() / 3600).to_numpy().reshape(-1, 1)
    disk = data["disk_percent"].astype(float).to_numpy()
    model = LinearRegression().fit(hours, disk)
    slope = float(model.coef_[0])  # % per hour
    r2 = float(model.score(hours, disk)) if np.ptp(disk) > 0 else 1.0
    current = float(disk[-1])
    result = DiskForecast(
        status="stable",
        current_percent=round(current, 1),
        growth_per_day=round(slope * 24, 2) + 0.0,  # + 0.0 turns -0.0 into 0.0
        confidence=round(max(r2, 0.0), 2),
        samples=samples,
    )
    if current >= threshold:
        result.status = "full"
        result.hours_left = 0.0
        return result
    if slope * 24 < STABLE_GROWTH_PER_DAY:
        return result

    # Solve threshold = intercept + slope * h  for h, then measure from "now".
    hits_at = origin + pd.Timedelta(hours=(threshold - float(model.intercept_)) / slope)
    hits_at = hits_at.round("s").to_pydatetime()
    if hits_at - now > HORIZON:
        return result
    hours_left = max((hits_at - now).total_seconds() / 3600, 0.0)
    result.hits_threshold_at = hits_at
    result.hours_left = round(hours_left, 1)
    result.status = classify(hours_left)
    return result
