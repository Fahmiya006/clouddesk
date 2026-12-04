"""Loads metric history from PostgreSQL and runs the anomaly + forecast models on it.

The database averages raw points into time buckets first (date_bin), so we load a few
hundred rows per server into pandas, never millions. Every query filters by org_id.
"""

import uuid
from dataclasses import asdict
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.insights.anomaly import Method, detect_spikes
from app.modules.insights.forecast import THRESHOLD, forecast_disk
from app.modules.servers.models import MetricPoint, Server

ANOMALY_WINDOW = timedelta(hours=24)
ANOMALY_BUCKET = timedelta(minutes=5)  # 288 points per server per day
FORECAST_WINDOW = timedelta(days=7)  # = metric retention
FORECAST_BUCKET = timedelta(hours=1)
MAX_SERVERS = 200
MAX_SPIKES = 50
STATUS_ORDER = ["full", "critical", "warning", "ok", "stable", "insufficient_data"]


def load_buckets(
    db: Session,
    org_id: uuid.UUID,
    server_ids: list[uuid.UUID],
    columns: list[str],
    start: datetime,
    end: datetime,
    bucket: timedelta,
) -> pd.DataFrame:
    """Averaged metrics per server per bucket, as a DataFrame: server_id, t, <columns>."""
    t = func.date_bin(literal(bucket), MetricPoint.recorded_at, literal(start)).label("t")
    rows = db.execute(
        select(
            MetricPoint.server_id,
            t,
            *[func.avg(getattr(MetricPoint, c)).label(c) for c in columns],
        )
        .where(
            MetricPoint.org_id == org_id,
            MetricPoint.server_id.in_(server_ids),
            MetricPoint.recorded_at >= start,
            MetricPoint.recorded_at < end,
        )
        .group_by(MetricPoint.server_id, t)
        .order_by(MetricPoint.server_id, t)
    ).all()
    frame = pd.DataFrame(rows, columns=["server_id", "t", *columns])
    if not frame.empty:
        frame["t"] = pd.to_datetime(frame["t"], utc=True)
        frame[columns] = frame[columns].astype(float)
    return frame


def predictive_insights(
    db: Session, org_id: uuid.UUID, method: Method = "zscore", now: datetime | None = None
) -> dict:
    now = now or utcnow()
    servers = list(
        db.scalars(
            select(Server).where(Server.org_id == org_id).order_by(Server.name).limit(MAX_SERVERS)
        )
    )
    names = {s.id: s.name for s in servers}
    ids = list(names)
    spikes, forecasts = [], []
    if ids:
        recent = load_buckets(
            db,
            org_id,
            ids,
            ["cpu_percent", "memory_percent"],
            now - ANOMALY_WINDOW,
            now,
            ANOMALY_BUCKET,
        )
        week = load_buckets(
            db, org_id, ids, ["disk_percent"], now - FORECAST_WINDOW, now, FORECAST_BUCKET
        )
        recent_by = dict(tuple(recent.groupby("server_id"))) if not recent.empty else {}
        week_by = dict(tuple(week.groupby("server_id"))) if not week.empty else {}
        for sid in ids:
            base = {"server_id": sid, "server_name": names[sid]}
            if sid in recent_by:
                for spike in detect_spikes(recent_by[sid], method=method):
                    spikes.append({**base, **asdict(spike)})
            frame = week_by.get(sid, pd.DataFrame(columns=["t", "disk_percent"]))
            forecasts.append({**base, **asdict(forecast_disk(frame, now))})

    spikes.sort(key=lambda s: s["start"], reverse=True)
    forecasts.sort(key=lambda f: (STATUS_ORDER.index(f["status"]), f["hours_left"] or float("inf")))
    return {
        "generated_at": now,
        "method": method,
        "anomaly_window_hours": int(ANOMALY_WINDOW.total_seconds() // 3600),
        "forecast_window_days": FORECAST_WINDOW.days,
        "threshold_percent": THRESHOLD,
        "servers_analyzed": len(ids),
        "spikes": spikes[:MAX_SPIKES],
        "disk_forecasts": forecasts,
    }
