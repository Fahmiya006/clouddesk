"""Builds alert emails and decides who receives them (the org's owners and admins)."""

import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.modules.alerts.models import Alert, AlertRule
from app.modules.notifications.email import send_email
from app.modules.orgs.models import Membership, Role
from app.modules.users.models import User


def alert_recipients(db: Session, org_id: uuid.UUID) -> list[str]:
    return list(
        db.scalars(
            select(User.email)
            .join(Membership, Membership.user_id == User.id)
            .where(
                Membership.org_id == org_id,
                Membership.role.in_([Role.OWNER, Role.ADMIN]),
                User.deleted_at.is_(None),
            )
            .order_by(User.email)
        )
    )


def send_alert_notification(db: Session, alert_id: uuid.UUID, event: str) -> bool:
    """Email the org about an alert that started firing or resolved. Returns True if sent."""
    alert = db.get(Alert, alert_id)
    if alert is None:
        return False
    rule = db.get(AlertRule, alert.rule_id)
    recipients = alert_recipients(db, alert.org_id)
    if rule is None or not recipients:
        return False

    if event == "firing":
        subject = f"[CloudDesk] {alert.severity.upper()}: {rule.name}"
        intro = "An alert is FIRING."
    else:
        subject = f"[CloudDesk] RESOLVED: {rule.name}"
        intro = "An alert has RESOLVED."
    link = f"{get_settings().app_base_url}/alerts"
    body = (
        f"{intro}\n\n"
        f"Rule:      {rule.name}\n"
        f"Severity:  {alert.severity}\n"
        f"Details:   {alert.message}\n"
        f"Started:   {alert.started_at:%Y-%m-%d %H:%M:%S} UTC\n"
        + (f"Resolved:  {alert.resolved_at:%Y-%m-%d %H:%M:%S} UTC\n" if alert.resolved_at else "")
        + f"\nOpen CloudDesk: {link}\n"
    )
    send_email(recipients, subject, body)
    return True
