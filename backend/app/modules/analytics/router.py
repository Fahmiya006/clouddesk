"""Analytics: metric trends, reports (JSON or CSV) and the dashboard overview."""

import uuid
from datetime import datetime, timedelta
from typing import Annotated, Literal

from fastapi import APIRouter, Query
from pydantic import AwareDatetime

from app.core.cache import cached
from app.core.config import get_settings
from app.core.exceptions import ValidationAppError
from app.core.export import csv_response
from app.core.models import utcnow
from app.modules.analytics import service
from app.modules.analytics.schemas import (
    IncidentReport,
    InfrastructureReport,
    MetricSeries,
    Overview,
    ServerReportRow,
    UptimeReport,
    UptimeReportRow,
)
from app.modules.auth.dependencies import DbSession
from app.modules.orgs.dependencies import ViewerAccess
from app.modules.servers import service as server_service

router = APIRouter(prefix="/orgs/{org_id}", tags=["analytics"])

From = Annotated[AwareDatetime | None, Query(alias="from", description="Start (ISO 8601)")]
To = Annotated[AwareDatetime | None, Query(alias="to", description="End (ISO 8601), default now")]
Format = Literal["json", "csv"]
RANGES = {
    "1h": timedelta(hours=1),
    "24h": timedelta(hours=24),
    "7d": timedelta(days=7),
    "30d": timedelta(days=30),
}


def _analytics_ttl() -> int:
    return get_settings().analytics_cache_ttl_seconds


def _filename(kind: str, start: datetime, end: datetime) -> str:
    return f"clouddesk-{kind}-{start:%Y%m%d}-{end:%Y%m%d}.csv"


@router.get("/overview", response_model=Overview)
def overview(access: ViewerAccess, db: DbSession):
    """Counts for the dashboard home page. Cached ~30 s; new data clears it."""
    return cached(
        access.org_id, "overview", {}, Overview, lambda: service.overview(db, access.org_id)
    )


@router.get("/servers/{server_id}/metrics", response_model=MetricSeries)
def server_metrics(
    server_id: uuid.UUID,
    access: ViewerAccess,
    db: DbSession,
    range_name: Annotated[Literal["1h", "24h", "7d", "30d"] | None, Query(alias="range")] = None,
    start: From = None,
    end: To = None,
    metrics: Annotated[str, Query(description="Comma-separated")] = "cpu_percent,memory_percent",
):
    """CPU / memory / disk / network trend for one server, averaged into time buckets."""
    server_service.get_server(db, access.org_id, server_id)  # 404 if not in this org
    names = [m.strip() for m in metrics.split(",") if m.strip()]
    unknown = set(names) - set(service.METRICS)
    if not names or unknown:
        raise ValidationAppError(f"metrics must be from: {', '.join(service.METRICS)}.")

    def compute():
        period_start, period_end = start, end
        if range_name:
            period_end = utcnow()
            period_start = period_end - RANGES[range_name]
        period_start, period_end = service.resolve_period(period_start, period_end)
        return service.server_metric_series(
            db, access.org_id, server_id, names, period_start, period_end
        )

    # Keyed on the request as sent ("range=1h", not the computed times), so polling hits.
    params = {"server": server_id, "range": range_name, "from": start, "to": end, "m": names}
    return cached(access.org_id, "server_metrics", params, MetricSeries, compute, _analytics_ttl())


@router.get("/reports/infrastructure", response_model=InfrastructureReport)
def infrastructure_report(
    access: ViewerAccess,
    db: DbSession,
    start: From = None,
    end: To = None,
    server_id: Annotated[list[uuid.UUID] | None, Query(description="Repeat to filter")] = None,
    tag: Annotated[str | None, Query(max_length=50)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: uuid.UUID | None = None,
    format: Format = "json",
):
    """Per server: average, maximum and 95th percentile of CPU, memory, disk, load, network."""
    # Cache key uses the times as sent: a default ("last 24 h") request has no times.
    sent = {"from": start, "to": end}
    start, end = service.resolve_period(start, end)
    if format == "json":
        params = sent | {"servers": server_id, "tag": tag}
        params |= {"limit": limit, "cursor": cursor}
        return cached(
            access.org_id,
            "report_infrastructure",
            params,
            InfrastructureReport,
            lambda: service.infrastructure_report(
                db, access.org_id, start, end, server_id, tag, limit, cursor
            ),
            _analytics_ttl(),
        )
    report = service.infrastructure_report(
        db, access.org_id, start, end, server_id, tag, 1000, cursor
    )
    if format == "csv":
        return csv_response(
            report["items"],
            list(ServerReportRow.model_fields),
            _filename("infrastructure", start, end),
        )
    return report


@router.get("/reports/uptime", response_model=UptimeReport)
def uptime_report(
    access: ViewerAccess,
    db: DbSession,
    start: From = None,
    end: To = None,
    monitor_id: Annotated[list[uuid.UUID] | None, Query(description="Repeat to filter")] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: uuid.UUID | None = None,
    format: Format = "json",
):
    """Per application: uptime %, failed checks and response times for the period."""
    # Cache key uses the times as sent: a default ("last 24 h") request has no times.
    sent = {"from": start, "to": end}
    start, end = service.resolve_period(start, end)
    if format == "json":
        params = sent | {"monitors": monitor_id}
        params |= {"limit": limit, "cursor": cursor}
        return cached(
            access.org_id,
            "report_uptime",
            params,
            UptimeReport,
            lambda: service.uptime_report(db, access.org_id, start, end, monitor_id, limit, cursor),
            _analytics_ttl(),
        )
    report = service.uptime_report(db, access.org_id, start, end, monitor_id, 1000, cursor)
    if format == "csv":
        return csv_response(
            report["items"], list(UptimeReportRow.model_fields), _filename("uptime", start, end)
        )
    return report


@router.get("/reports/incidents", response_model=IncidentReport)
def incident_report(
    access: ViewerAccess, db: DbSession, start: From = None, end: To = None, format: Format = "json"
):
    """Incident counts by status and severity, mean time to acknowledge/resolve, top targets."""
    # Cache key uses the times as sent: a default ("last 24 h") request has no times.
    sent = {"from": start, "to": end}
    start, end = service.resolve_period(start, end)
    if format == "json":
        return cached(
            access.org_id,
            "report_incidents",
            sent,
            IncidentReport,
            lambda: service.incident_report(db, access.org_id, start, end),
            _analytics_ttl(),
        )
    report = service.incident_report(db, access.org_id, start, end)
    if format == "csv":
        rows = [{"metric": "total", "value": report["total"]}]
        rows += [{"metric": f"status_{k}", "value": v} for k, v in report["by_status"].items()]
        rows += [{"metric": f"severity_{k}", "value": v} for k, v in report["by_severity"].items()]
        rows += [
            {
                "metric": "mean_time_to_acknowledge_seconds",
                "value": report["mean_time_to_acknowledge_seconds"],
            },
            {
                "metric": "mean_time_to_resolve_seconds",
                "value": report["mean_time_to_resolve_seconds"],
            },
        ]
        rows += [
            {"metric": f"day_{d['day']:%Y-%m-%d}", "value": d["incidents"]}
            for d in report["per_day"]
        ]
        return csv_response(rows, ["metric", "value"], _filename("incidents", start, end))
    return report
