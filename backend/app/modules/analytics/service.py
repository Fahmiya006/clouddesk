"""Historical reports. All maths happens inside PostgreSQL (GROUP BY, AVG, percentiles),
so we send small summaries instead of millions of raw rows.

Every query filters by org_id first: reports can never mix organisations.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import Integer, any_, case, cast, func, literal, select
from sqlalchemy.orm import Session

from app.core.exceptions import ValidationAppError
from app.core.models import utcnow
from app.modules.alerts.models import Alert
from app.modules.incidents.models import Incident
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.servers.models import MetricPoint, Server

METRICS = (
    "cpu_percent",
    "memory_percent",
    "disk_percent",
    "load_1m",
    "net_in_bytes_per_sec",
    "net_out_bytes_per_sec",
)
NICE_BUCKETS = [60, 300, 900, 1800, 3600, 7200, 21600, 43200, 86400]
MAX_SPAN = timedelta(days=90)
MAX_POINTS = 200


def resolve_period(start: datetime | None, end: datetime | None) -> tuple[datetime, datetime]:
    """Default to the last 24 hours; refuse silly ranges."""
    end = end or utcnow()
    start = start or end - timedelta(hours=24)
    if start >= end:
        raise ValidationAppError("'from' must be before 'to'.")
    if end - start > MAX_SPAN:
        raise ValidationAppError("The period can be at most 90 days.")
    return start, end


def pick_bucket(start: datetime, end: datetime) -> int:
    """Smallest 'nice' bucket that keeps a chart under ~200 points."""
    span = (end - start).total_seconds()
    for seconds in NICE_BUCKETS:
        if span / seconds <= MAX_POINTS:
            return seconds
    return NICE_BUCKETS[-1]


def _round(value, digits=2):
    return round(float(value), digits) if value is not None else None


# --- Server metrics -------------------------------------------------------------------


def server_metric_series(
    db: Session,
    org_id: uuid.UUID,
    server_id: uuid.UUID,
    metrics: list[str],
    start: datetime,
    end: datetime,
) -> dict:
    """Averaged time series for one server, e.g. for the CPU chart."""
    bucket = pick_bucket(start, end)
    bucket_start = func.date_bin(
        literal(timedelta(seconds=bucket)), MetricPoint.recorded_at, literal(start)
    )
    rows = db.execute(
        select(bucket_start.label("bucket"), *[func.avg(getattr(MetricPoint, m)) for m in metrics])
        .where(
            MetricPoint.org_id == org_id,
            MetricPoint.server_id == server_id,
            MetricPoint.recorded_at >= start,
            MetricPoint.recorded_at < end,
        )
        .group_by("bucket")
        .order_by("bucket")
    ).all()
    series = {m: [] for m in metrics}
    for row in rows:
        for i, metric in enumerate(metrics, start=1):
            series[metric].append({"t": row[0], "v": _round(row[i])})
    return {"from": start, "to": end, "bucket_seconds": bucket, "series": series}


def infrastructure_report(
    db: Session,
    org_id: uuid.UUID,
    start: datetime,
    end: datetime,
    server_ids: list[uuid.UUID] | None,
    tag: str | None,
    limit: int,
    cursor: uuid.UUID | None,
) -> dict:
    """Per-server summary (avg / max / 95th percentile) of every metric, paginated by server."""
    servers_stmt = select(Server).where(Server.org_id == org_id)
    if server_ids:
        servers_stmt = servers_stmt.where(Server.id.in_(server_ids))
    if tag:
        servers_stmt = servers_stmt.where(literal(tag) == any_(Server.tags))
    if cursor:
        servers_stmt = servers_stmt.where(Server.id > cursor)
    servers = list(db.scalars(servers_stmt.order_by(Server.id).limit(limit + 1)))
    has_more = len(servers) > limit
    servers = servers[:limit]

    stats = {}
    if servers:
        columns = [func.count().label("samples")]
        for m in METRICS:
            col = getattr(MetricPoint, m)
            columns += [
                func.avg(col).label(f"{m}_avg"),
                func.max(col).label(f"{m}_max"),
                func.percentile_cont(0.95).within_group(col).label(f"{m}_p95"),
            ]
        rows = db.execute(
            select(MetricPoint.server_id, *columns)
            .where(
                MetricPoint.org_id == org_id,
                MetricPoint.server_id.in_([s.id for s in servers]),
                MetricPoint.recorded_at >= start,
                MetricPoint.recorded_at < end,
            )
            .group_by(MetricPoint.server_id)
        ).all()
        stats = {row.server_id: row._mapping for row in rows}

    items = []
    for server in servers:
        row = stats.get(server.id, {})
        item = {
            "server_id": server.id,
            "server_name": server.name,
            "tags": server.tags,
            "status": server.status,
            "samples": row.get("samples", 0),
        }
        for m in METRICS:
            for agg in ("avg", "max", "p95"):
                item[f"{m}_{agg}"] = _round(row.get(f"{m}_{agg}"))
        items.append(item)
    return {
        "from": start,
        "to": end,
        "items": items,
        "next_cursor": str(servers[-1].id) if has_more else None,
        "has_more": has_more,
    }


# --- Uptime -----------------------------------------------------------------------------


def uptime_report(
    db: Session,
    org_id: uuid.UUID,
    start: datetime,
    end: datetime,
    monitor_ids: list[uuid.UUID] | None,
    limit: int,
    cursor: uuid.UUID | None,
) -> dict:
    """Per-application uptime % and response times for the period."""
    monitors_stmt = select(Monitor).where(Monitor.org_id == org_id)
    if monitor_ids:
        monitors_stmt = monitors_stmt.where(Monitor.id.in_(monitor_ids))
    if cursor:
        monitors_stmt = monitors_stmt.where(Monitor.id > cursor)
    monitors = list(db.scalars(monitors_stmt.order_by(Monitor.id).limit(limit + 1)))
    has_more = len(monitors) > limit
    monitors = monitors[:limit]

    stats = {}
    if monitors:
        rows = db.execute(
            select(
                CheckResult.monitor_id,
                func.count().label("checks"),
                func.sum(cast(~CheckResult.is_up, Integer)).label("failures"),
                func.avg(CheckResult.response_time_ms).label("avg_ms"),
                func.percentile_cont(0.95).within_group(CheckResult.response_time_ms).label("p95"),
                func.max(CheckResult.response_time_ms).label("max_ms"),
            )
            .where(
                CheckResult.monitor_id.in_([m.id for m in monitors]),
                CheckResult.checked_at >= start,
                CheckResult.checked_at < end,
            )
            .group_by(CheckResult.monitor_id)
        ).all()
        stats = {row.monitor_id: row for row in rows}

    items = []
    for monitor in monitors:
        row = stats.get(monitor.id)
        checks = row.checks if row else 0
        failures = int(row.failures or 0) if row else 0
        items.append(
            {
                "monitor_id": monitor.id,
                "monitor_name": monitor.name,
                "url": monitor.url,
                "current_status": monitor.current_status,
                "checks": checks,
                "failures": failures,
                "uptime_percent": round((checks - failures) * 100 / checks, 3) if checks else None,
                "avg_response_ms": _round(row.avg_ms, 1) if row else None,
                "p95_response_ms": _round(row.p95, 1) if row else None,
                "max_response_ms": row.max_ms if row else None,
            }
        )
    return {
        "from": start,
        "to": end,
        "items": items,
        "next_cursor": str(monitors[-1].id) if has_more else None,
        "has_more": has_more,
    }


# --- Incidents ------------------------------------------------------------------------------


def incident_report(db: Session, org_id: uuid.UUID, start: datetime, end: datetime) -> dict:
    """Counts and response times (MTTA / MTTR) for incidents opened in the period."""
    in_period = [
        Incident.org_id == org_id,
        Incident.created_at >= start,
        Incident.created_at < end,
    ]
    seconds = lambda later: func.extract("epoch", later - Incident.created_at)  # noqa: E731
    totals = db.execute(
        select(
            func.count().label("total"),
            func.count().filter(Incident.status == "open").label("open"),
            func.count().filter(Incident.status == "acknowledged").label("acknowledged"),
            func.count().filter(Incident.status == "resolved").label("resolved"),
            func.avg(seconds(Incident.acknowledged_at)).label("mtta"),
            func.avg(seconds(Incident.resolved_at)).label("mttr"),
        ).where(*in_period)
    ).one()
    by_severity = dict(
        db.execute(
            select(Incident.severity, func.count()).where(*in_period).group_by(Incident.severity)
        ).all()
    )
    target_name = func.coalesce(Server.name, Monitor.name)
    top_targets = db.execute(
        select(target_name.label("name"), func.count().label("incidents"))
        .select_from(Incident)
        .outerjoin(Server, Server.id == Incident.server_id)
        .outerjoin(Monitor, Monitor.id == Incident.monitor_id)
        .where(*in_period)
        .group_by(target_name)
        .order_by(func.count().desc())
        .limit(5)
    ).all()
    day = func.date_trunc("day", Incident.created_at)
    per_day = db.execute(
        select(day.label("day"), func.count()).where(*in_period).group_by(day).order_by(day)
    ).all()
    alert_counts = dict(
        db.execute(
            select(Alert.severity, func.count())
            .where(Alert.org_id == org_id, Alert.started_at >= start, Alert.started_at < end)
            .group_by(Alert.severity)
        ).all()
    )
    return {
        "from": start,
        "to": end,
        "total": totals.total,
        "by_status": {
            "open": totals.open,
            "acknowledged": totals.acknowledged,
            "resolved": totals.resolved,
        },
        "by_severity": {s: by_severity.get(s, 0) for s in ("info", "warning", "critical")},
        "mean_time_to_acknowledge_seconds": _round(totals.mtta, 0),
        "mean_time_to_resolve_seconds": _round(totals.mttr, 0),
        "top_targets": [{"name": r.name, "incidents": r.incidents} for r in top_targets],
        "per_day": [{"day": r[0], "incidents": r[1]} for r in per_day],
        "alerts_by_severity": {s: alert_counts.get(s, 0) for s in ("info", "warning", "critical")},
    }


# --- Overview (dashboard home) -------------------------------------------------------------


def overview(db: Session, org_id: uuid.UUID) -> dict:
    monitor_counts = dict(
        db.execute(
            select(Monitor.current_status, func.count())
            .where(Monitor.org_id == org_id)
            .group_by(Monitor.current_status)
        ).all()
    )
    server_counts = dict(
        db.execute(
            select(Server.status, func.count())
            .where(Server.org_id == org_id)
            .group_by(Server.status)
        ).all()
    )
    open_incidents = db.scalar(
        select(func.count())
        .select_from(Incident)
        .where(Incident.org_id == org_id, Incident.status.in_(("open", "acknowledged")))
    )
    firing = db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(Alert.org_id == org_id, Alert.status == "firing")
    )
    since = utcnow() - timedelta(hours=24)
    checks, ups = db.execute(
        select(func.count(), func.sum(case((CheckResult.is_up, 1), else_=0)))
        .join(Monitor, Monitor.id == CheckResult.monitor_id)
        .where(Monitor.org_id == org_id, CheckResult.checked_at >= since)
    ).one()
    return {
        "monitors": {s: monitor_counts.get(s, 0) for s in ("up", "down", "pending", "paused")},
        "servers": {s: server_counts.get(s, 0) for s in ("online", "offline", "pending")},
        "open_incidents": open_incidents,
        "firing_alerts": firing,
        "uptime_24h_percent": round(ups * 100 / checks, 3) if checks else None,
    }
