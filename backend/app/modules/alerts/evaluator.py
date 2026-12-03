"""The alert evaluator: decides, for each rule, whether something is wrong.

State machine (ARCHITECTURE.md section 8):

    OK --condition true--> PENDING --still true after for_seconds--> FIRING
    PENDING --condition false--> OK            FIRING --condition false--> OK (alert resolved)

Notifications go out only on the transitions to FIRING and back to OK, so a
problem that continues for hours produces ONE alert, ONE incident, ONE email.
"""

import logging
import operator
import uuid
from collections.abc import Callable
from datetime import datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.alerts.models import Alert, AlertRule
from app.modules.audit import service as audit
from app.modules.incidents import service as incidents
from app.modules.logs import service as logs
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.orgs.models import Organization
from app.modules.servers.models import MetricPoint, Server

logger = logging.getLogger(__name__)

OFFLINE_AFTER = timedelta(minutes=3)
OPERATORS = {"gt": operator.gt, "gte": operator.ge, "lt": operator.lt, "lte": operator.le}
OPERATOR_TEXT = {"gt": ">", "gte": "≥", "lt": "<", "lte": "≤"}
METRIC_TEXT = {
    "cpu_percent": "CPU",
    "memory_percent": "Memory",
    "disk_percent": "Disk",
    "response_time_ms": "Response time",
}
AGGREGATES = {"avg": func.avg, "max": func.max, "min": func.min}

# Called with (alert_id, event) when an email should be sent. The Celery task plugs
# itself in here; tests plug in a list so they can see what would be sent.
Notifier = Callable[[uuid.UUID, str], None]


# --- Measuring --------------------------------------------------------------------


def _aggregate(db: Session, column, filters, rule: AlertRule, order_column) -> float | None:
    if rule.aggregation == "last":
        return db.scalar(select(column).where(*filters).order_by(order_column.desc()).limit(1))
    value = db.scalar(select(AGGREGATES[rule.aggregation](column)).where(*filters))
    return float(value) if value is not None else None


def measure(db: Session, rule: AlertRule, now: datetime) -> tuple[bool, float | None, str]:
    """Return (condition_is_true, measured_value, human_readable_message)."""
    since = now - timedelta(seconds=rule.window_seconds)

    if rule.metric == "server_offline":
        server = db.get(Server, rule.server_id)
        # A server that has never reported isn't "offline", it's still being set up.
        if server is None or server.last_seen_at is None:
            return False, None, ""
        silent_for = (now - server.last_seen_at).total_seconds()
        return (
            silent_for > OFFLINE_AFTER.total_seconds(),
            silent_for,
            f"Server {server.name} has not reported for {int(silent_for // 60)} min",
        )

    if rule.metric == "status_down":
        monitor = db.get(Monitor, rule.monitor_id)
        if monitor is None:
            return False, None, ""
        down = monitor.is_active and monitor.current_status == "down"
        last_error = db.scalar(
            select(CheckResult.error)
            .where(CheckResult.monitor_id == monitor.id)
            .order_by(CheckResult.id.desc())
            .limit(1)
        )
        return down, 1.0 if down else 0.0, f"{monitor.name} is DOWN ({last_error or 'failing'})"

    if rule.metric == "response_time_ms":
        target = db.get(Monitor, rule.monitor_id)
        value = _aggregate(
            db,
            CheckResult.response_time_ms,
            [CheckResult.monitor_id == rule.monitor_id, CheckResult.checked_at >= since],
            rule,
            CheckResult.checked_at,
        )
    else:  # cpu_percent / memory_percent / disk_percent
        target = db.get(Server, rule.server_id)
        column = getattr(MetricPoint, rule.metric)
        value = _aggregate(
            db,
            column,
            [MetricPoint.server_id == rule.server_id, MetricPoint.recorded_at >= since],
            rule,
            MetricPoint.recorded_at,
        )

    if value is None or target is None:  # no data in the window: nothing to judge
        return False, None, ""
    breached = OPERATORS[rule.operator](value, rule.threshold)
    message = (
        f"{target.name}: {METRIC_TEXT[rule.metric]} {rule.aggregation} over "
        f"{rule.window_seconds // 60 or 1} min is {value:.1f} "
        f"({OPERATOR_TEXT[rule.operator]} {rule.threshold:g})"
    )
    return breached, value, message


# --- The state machine ------------------------------------------------------------------


def _is_muted(rule: AlertRule, now: datetime) -> bool:
    return rule.muted_until is not None and rule.muted_until > now


def _fire(db: Session, rule: AlertRule, value: float | None, message: str, now: datetime) -> Alert:
    alert = Alert(
        org_id=rule.org_id,
        rule_id=rule.id,
        status="firing",
        severity=rule.severity,
        triggered_value=value,
        message=message,
        started_at=now,
    )
    db.add(alert)
    db.flush()
    if rule.severity == "critical":
        incidents.open_or_join_incident(db, alert, message, rule.monitor_id, rule.server_id)
    audit.record(db, rule.org_id, "alert.fired", "alert", alert.id, details={"rule": rule.name})
    level = {"critical": "critical", "warning": "warning"}.get(rule.severity, "info")
    logs.write(
        db,
        rule.org_id,
        level,
        "alerts",
        f"Alert FIRING: {rule.name}: {message}",
        server_id=rule.server_id,
        monitor_id=rule.monitor_id,
        alert_id=alert.id,
        value=value,
        severity=rule.severity,
    )
    return alert


def _resolve_firing_alert(db: Session, rule: AlertRule, now: datetime) -> Alert | None:
    alert = db.scalar(select(Alert).where(Alert.rule_id == rule.id, Alert.status == "firing"))
    if alert is None:
        return None
    alert.status = "resolved"
    alert.resolved_at = now
    incidents.on_alert_resolved(db, alert)
    audit.record(db, rule.org_id, "alert.resolved", "alert", alert.id)
    logs.write(
        db,
        rule.org_id,
        "info",
        "alerts",
        f"Alert resolved: {rule.name}",
        server_id=rule.server_id,
        monitor_id=rule.monitor_id,
        alert_id=alert.id,
    )
    return alert


def evaluate_rule(
    db: Session, rule: AlertRule, notify: Notifier, now: datetime | None = None
) -> str:
    """Evaluate one rule, move its state, and commit. Returns the new state."""
    now = now or utcnow()
    breached, value, message = measure(db, rule, now)
    rule.last_evaluated_at = now
    rule.last_value = value
    to_notify: list[tuple[uuid.UUID, str]] = []

    if breached:
        if rule.state == "ok":
            rule.state, rule.state_changed_at = "pending", now
        if rule.state == "pending":
            held_for = (now - rule.state_changed_at).total_seconds()
            if held_for >= rule.for_seconds:
                alert = _fire(db, rule, value, message, now)
                rule.state, rule.state_changed_at = "firing", now
                to_notify.append((alert.id, "firing"))
        # Already FIRING: the problem continues. No new alert, incident or email.
    elif rule.state != "ok":
        if rule.state == "firing":
            alert = _resolve_firing_alert(db, rule, now)
            if alert is not None:
                to_notify.append((alert.id, "resolved"))
        rule.state, rule.state_changed_at = "ok", now

    db.commit()  # save first, THEN queue emails, so the email task can read the alert
    if not _is_muted(rule, now):
        for alert_id, event in to_notify:
            notify(alert_id, event)
    return rule.state


def evaluate_rules(
    db: Session,
    notify: Notifier,
    monitor_id: uuid.UUID | None = None,
    server_id: uuid.UUID | None = None,
) -> int:
    """Evaluate all enabled rules (or just one target's rules). Returns how many ran."""
    active_orgs = select(Organization.id).where(Organization.deleted_at.is_(None))
    stmt = select(AlertRule).where(
        AlertRule.is_enabled.is_(True), AlertRule.org_id.in_(active_orgs)
    )
    if monitor_id is not None:
        stmt = stmt.where(AlertRule.monitor_id == monitor_id)
    if server_id is not None:
        stmt = stmt.where(AlertRule.server_id == server_id)
    rules = db.scalars(stmt.order_by(AlertRule.id)).all()
    for rule in rules:
        try:
            evaluate_rule(db, rule, notify)
        except Exception:  # one broken rule must not stop the others
            db.rollback()
            logger.exception("Failed to evaluate alert rule %s", rule.id)
    return len(rules)


def mark_offline_servers(db: Session, now: datetime | None = None) -> int:
    """Servers that stopped reporting become 'offline' (shown in the UI)."""
    now = now or utcnow()
    servers = db.scalars(
        select(Server).where(Server.status == "online", Server.last_seen_at < now - OFFLINE_AFTER)
    ).all()
    for server in servers:
        server.status = "offline"
        logs.write(
            db,
            server.org_id,
            "warning",
            "agent",
            f"Server {server.name} went offline (no data for 3 minutes)",
            server_id=server.id,
            last_seen_at=server.last_seen_at,
        )
    db.commit()
    return len(servers)
