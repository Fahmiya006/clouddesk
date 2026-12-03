"""Alert rule CRUD and alert history. Every query is filtered by org_id."""

import uuid
from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.core.models import utcnow
from app.core.pagination import PageParams, paginate
from app.modules.alerts.models import Alert, AlertRule
from app.modules.alerts.schemas import AlertRuleCreate, AlertRuleUpdate, _check_threshold
from app.modules.audit import service as audit
from app.modules.incidents import service as incidents
from app.modules.monitors.models import Monitor
from app.modules.servers.models import Server


def _ensure_target_in_org(db: Session, org_id: uuid.UUID, data: AlertRuleCreate) -> None:
    if data.server_id is not None:
        found = db.scalar(
            select(Server.id).where(Server.id == data.server_id, Server.org_id == org_id)
        )
        if found is None:
            raise NotFoundError("Server not found.")
    if data.monitor_id is not None:
        found = db.scalar(
            select(Monitor.id).where(Monitor.id == data.monitor_id, Monitor.org_id == org_id)
        )
        if found is None:
            raise NotFoundError("Monitor not found.")


def create_rule(
    db: Session, org_id: uuid.UUID, user_id: uuid.UUID | None, data: AlertRuleCreate
) -> AlertRule:
    _ensure_target_in_org(db, org_id, data)
    rule = AlertRule(org_id=org_id, created_by=user_id, **data.model_dump())
    db.add(rule)
    db.flush()
    audit.record(
        db,
        org_id,
        "alert_rule.created",
        "alert_rule",
        rule.id,
        user_id,
        {"name": rule.name, "metric": rule.metric},
    )
    db.commit()
    db.refresh(rule)
    return rule


def create_default_rule(
    db: Session,
    org_id: uuid.UUID,
    user_id: uuid.UUID | None,
    *,
    monitor: Monitor | None = None,
    server: Server | None = None,
) -> None:
    """Every new application gets a 'down' rule and every new server an 'offline' rule,
    so repeated failures open an incident without any setup. (The caller commits.)"""
    if monitor is not None:
        rule = AlertRule(
            org_id=org_id,
            created_by=user_id,
            name=f"{monitor.name} is down",
            target_type="monitor",
            monitor_id=monitor.id,
            metric="status_down",
            severity="critical",
        )
    elif server is not None:
        rule = AlertRule(
            org_id=org_id,
            created_by=user_id,
            name=f"{server.name} is offline",
            target_type="server",
            server_id=server.id,
            metric="server_offline",
            severity="critical",
        )
    else:
        return
    db.add(rule)


def list_rules(
    db: Session,
    org_id: uuid.UUID,
    params: PageParams,
    monitor_id: uuid.UUID | None = None,
    server_id: uuid.UUID | None = None,
) -> dict:
    stmt = select(AlertRule).where(AlertRule.org_id == org_id)
    if monitor_id:
        stmt = stmt.where(AlertRule.monitor_id == monitor_id)
    if server_id:
        stmt = stmt.where(AlertRule.server_id == server_id)
    return paginate(db, stmt, AlertRule.id, params)


def get_rule(db: Session, org_id: uuid.UUID, rule_id: uuid.UUID) -> AlertRule:
    rule = db.scalar(select(AlertRule).where(AlertRule.id == rule_id, AlertRule.org_id == org_id))
    if rule is None:
        raise NotFoundError("Alert rule not found.")
    return rule


def _close_firing_alert(db: Session, rule: AlertRule) -> None:
    alert = db.scalar(select(Alert).where(Alert.rule_id == rule.id, Alert.status == "firing"))
    if alert is not None:
        alert.status = "resolved"
        alert.resolved_at = utcnow()
        incidents.on_alert_resolved(db, alert)


def update_rule(
    db: Session, org_id: uuid.UUID, rule_id: uuid.UUID, user_id: uuid.UUID, data: AlertRuleUpdate
) -> AlertRule:
    rule = get_rule(db, org_id, rule_id)
    changes = data.model_dump(exclude_unset=True, exclude_none=True)
    _check_threshold(rule.metric, changes.get("threshold", rule.threshold))
    for field, value in changes.items():
        setattr(rule, field, value)
    # The rule's meaning may have changed, so start its state machine again.
    _close_firing_alert(db, rule)
    rule.state, rule.state_changed_at = "ok", utcnow()
    audit.record(
        db,
        org_id,
        "alert_rule.updated",
        "alert_rule",
        rule.id,
        user_id,
        {"changes": sorted(changes)},
    )
    db.commit()
    db.refresh(rule)
    return rule


def delete_rule(db: Session, org_id: uuid.UUID, rule_id: uuid.UUID, user_id: uuid.UUID) -> None:
    rule = get_rule(db, org_id, rule_id)
    _close_firing_alert(db, rule)
    audit.record(
        db, org_id, "alert_rule.deleted", "alert_rule", rule.id, user_id, {"name": rule.name}
    )
    db.delete(rule)
    db.commit()


def set_mute(
    db: Session,
    org_id: uuid.UUID,
    rule_id: uuid.UUID,
    user_id: uuid.UUID,
    until: datetime | None,
) -> AlertRule:
    """While muted, the rule keeps evaluating (history stays correct) but sends no email."""
    rule = get_rule(db, org_id, rule_id)
    rule.muted_until = until
    audit.record(
        db,
        org_id,
        "alert_rule.muted" if until else "alert_rule.unmuted",
        "alert_rule",
        rule.id,
        user_id,
    )
    db.commit()
    db.refresh(rule)
    return rule


def list_alerts(
    db: Session,
    org_id: uuid.UUID,
    params: PageParams,
    status: str | None,
    severity: str | None,
    rule_id: uuid.UUID | None,
) -> dict:
    stmt = select(Alert).where(Alert.org_id == org_id)
    if status:
        stmt = stmt.where(Alert.status == status)
    if severity:
        stmt = stmt.where(Alert.severity == severity)
    if rule_id:
        stmt = stmt.where(Alert.rule_id == rule_id)
    return paginate(db, stmt, Alert.id, params, newest_first=True)


def get_alert(db: Session, org_id: uuid.UUID, alert_id: uuid.UUID) -> Alert:
    alert = db.scalar(select(Alert).where(Alert.id == alert_id, Alert.org_id == org_id))
    if alert is None:
        raise NotFoundError("Alert not found.")
    return alert
