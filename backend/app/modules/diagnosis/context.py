"""Collects everything we know about an incident into one small, scrubbed dictionary.

The same dictionary feeds both the rule-based analyzer and the LLM prompt.
All queries filter by org_id. All text goes through scrub() before it is returned.
"""

import uuid
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.alerts.models import Alert, AlertRule
from app.modules.diagnosis.scrub import scrub, scrub_text
from app.modules.incidents import service as incidents
from app.modules.logs.models import LEVELS, LogRecord
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.servers.models import MetricPoint, Server

LOOKBACK = timedelta(hours=1)  # also look at what happened just before the incident
MAX_LOGS = 30
MAX_CHECKS = 20
METRICS = ("cpu_percent", "memory_percent", "disk_percent", "load_1m")


def _round(v, digits=1):
    return round(float(v), digits) if v is not None else None


def _window(incident, now: datetime) -> tuple[datetime, datetime]:
    return incident.created_at - LOOKBACK, incident.resolved_at or now


def _server_metrics(db: Session, org_id, server_id, start, end) -> dict:
    cols = []
    for m in METRICS:
        col = getattr(MetricPoint, m)
        cols += [func.avg(col).label(f"{m}_avg"), func.max(col).label(f"{m}_max")]
    row = (
        db.execute(
            select(func.count().label("samples"), *cols).where(
                MetricPoint.org_id == org_id,
                MetricPoint.server_id == server_id,
                MetricPoint.recorded_at >= start,
                MetricPoint.recorded_at < end,
            )
        )
        .one()
        ._mapping
    )
    latest = db.execute(
        select(*[getattr(MetricPoint, m) for m in METRICS], MetricPoint.recorded_at)
        .where(MetricPoint.org_id == org_id, MetricPoint.server_id == server_id)
        .order_by(MetricPoint.recorded_at.desc())
        .limit(1)
    ).first()
    return {
        "samples": row["samples"],
        **{f"{m}_avg": _round(row[f"{m}_avg"]) for m in METRICS},
        **{f"{m}_max": _round(row[f"{m}_max"]) for m in METRICS},
        "latest": {m: _round(latest[i]) for i, m in enumerate(METRICS)} if latest else None,
        "last_report_at": latest[-1].isoformat() if latest else None,
    }


def _monitor_checks(db: Session, monitor_id, start, end) -> dict:
    rows = db.execute(
        select(CheckResult)
        .where(
            CheckResult.monitor_id == monitor_id,
            CheckResult.checked_at >= start,
            CheckResult.checked_at < end,
        )
        .order_by(CheckResult.checked_at.desc())
        .limit(MAX_CHECKS)
    ).scalars()
    checks = [
        {
            "at": c.checked_at.isoformat(),
            "up": c.is_up,
            "status_code": c.status_code,
            "response_ms": c.response_time_ms,
            "error": scrub_text(c.error) if c.error else None,
        }
        for c in rows
    ]
    return {"recent_checks": checks, "failures": sum(1 for c in checks if not c["up"])}


def build_context(db: Session, org_id: uuid.UUID, incident_id: uuid.UUID) -> dict:
    incident = incidents.get_incident(db, org_id, incident_id)  # 404 if not in this org
    now = utcnow()
    start, end = _window(incident, now)

    alerts = db.execute(
        select(Alert, AlertRule)
        .join(AlertRule, AlertRule.id == Alert.rule_id)
        .where(Alert.org_id == org_id, Alert.incident_id == incident.id)
        .order_by(Alert.started_at)
        .limit(20)
    ).all()

    logs = select(LogRecord).where(
        LogRecord.org_id == org_id,
        LogRecord.created_at >= start,
        LogRecord.created_at < end,
        LogRecord.level_no >= LEVELS["info"],
    )
    target: dict = {"type": "server" if incident.server_id else "application"}
    metrics, checks = None, None
    if incident.server_id:
        logs = logs.where(LogRecord.server_id == incident.server_id)
        server = db.scalar(
            select(Server).where(Server.org_id == org_id, Server.id == incident.server_id)
        )
        if server:
            target |= {"name": server.name, "status": server.status, "os": server.os}
            metrics = _server_metrics(db, org_id, server.id, start, end)
    elif incident.monitor_id:
        logs = logs.where(LogRecord.monitor_id == incident.monitor_id)
        monitor = db.scalar(
            select(Monitor).where(Monitor.org_id == org_id, Monitor.id == incident.monitor_id)
        )
        if monitor:
            target |= {
                "name": monitor.name,
                "status": monitor.current_status,
                "method": monitor.method,
                "timeout_seconds": monitor.timeout_seconds,
                "expected_status_codes": monitor.expected_status_codes,
            }
            checks = _monitor_checks(db, monitor.id, start, end)
    # Most important first (errors before info), newest first within a level.
    log_rows = db.scalars(
        logs.order_by(LogRecord.level_no.desc(), LogRecord.created_at.desc()).limit(MAX_LOGS)
    )

    return scrub(
        {
            "incident": {
                "number": incident.number,
                "title": incident.title,
                "severity": incident.severity,
                "status": incident.status,
                "opened_at": incident.created_at.isoformat(),
                "resolved_at": incident.resolved_at.isoformat() if incident.resolved_at else None,
                "minutes_open": round((end - incident.created_at).total_seconds() / 60),
            },
            "target": target,
            "alerts": [
                {
                    "message": a.message,
                    "metric": r.metric,
                    "operator": r.operator,
                    "threshold": r.threshold,
                    "value": a.triggered_value,
                    "severity": a.severity,
                    "status": a.status,
                    "started_at": a.started_at.isoformat(),
                }
                for a, r in alerts
            ],
            "metrics": metrics,
            "checks": checks,
            "logs": [
                {
                    "at": log.created_at.isoformat(),
                    "level": log.level,
                    "source": log.source,
                    "message": log.message,
                    "context": log.context,
                }
                for log in log_rows
            ],
        }
    )
