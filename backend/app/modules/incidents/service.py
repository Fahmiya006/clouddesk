"""Incident logic: open / acknowledge / resolve, with a timeline event for every step.

De-duplication: while an incident is open or acknowledged for a server or monitor,
new alerts on that same target join it instead of opening another incident.
"""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.core.models import utcnow
from app.modules.alerts.models import Alert
from app.modules.audit import service as audit
from app.modules.correlation import service as correlation
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.logs import service as logs
from app.modules.orgs.models import Organization

SEVERITY_RANK = {"info": 0, "warning": 1, "critical": 2}
ACTIVE_STATUSES = ("open", "acknowledged")


def add_event(
    db: Session,
    incident: Incident,
    type_: str,
    actor_user_id: uuid.UUID | None = None,
    alert_id: uuid.UUID | None = None,
    body: str | None = None,
) -> None:
    db.add(
        IncidentEvent(
            incident_id=incident.id,
            type=type_,
            actor_user_id=actor_user_id,
            alert_id=alert_id,
            body=body,
        )
    )


def find_active_incident(
    db: Session,
    org_id: uuid.UUID,
    monitor_id: uuid.UUID | None,
    server_id: uuid.UUID | None,
) -> Incident | None:
    stmt = select(Incident).where(Incident.org_id == org_id, Incident.status.in_(ACTIVE_STATUSES))
    if monitor_id is not None:
        stmt = stmt.where(Incident.monitor_id == monitor_id)
    else:
        stmt = stmt.where(Incident.server_id == server_id)
    return db.scalar(stmt.order_by(Incident.created_at.desc()).limit(1))


def _next_number(db: Session, org_id: uuid.UUID) -> int:
    # Lock the organisation row so two workers can't hand out the same number.
    db.execute(select(Organization.id).where(Organization.id == org_id).with_for_update())
    current = db.scalar(select(func.max(Incident.number)).where(Incident.org_id == org_id))
    return (current or 0) + 1


def open_or_join_incident(
    db: Session,
    alert: Alert,
    title: str,
    monitor_id: uuid.UUID | None,
    server_id: uuid.UUID | None,
) -> Incident:
    """Attach a firing alert to an active incident, or open a new one.

    1. Same server/application already has an active incident: join it (de-duplication).
    2. Otherwise, a related alert fired in the last 5 minutes (shared tag, same host,
       metrics moving together; see correlation/): join that incident, so an alert storm
       becomes one incident whose first ("trigger") alert is the probable root cause.
    3. Otherwise open a new incident.
    """
    incident = find_active_incident(db, alert.org_id, monitor_id, server_id)
    reason = None
    if incident is None:
        match = correlation.find_correlated_incident(db, alert, server_id, monitor_id)
        if match is not None:
            incident, reason = match
    if incident is None:
        incident = Incident(
            org_id=alert.org_id,
            number=_next_number(db, alert.org_id),
            title=title[:200],
            status="open",
            severity=alert.severity,
            monitor_id=monitor_id,
            server_id=server_id,
        )
        db.add(incident)
        db.flush()
        add_event(db, incident, "created", alert_id=alert.id, body=alert.message)
        audit.record(db, alert.org_id, "incident.opened", "incident", incident.id)
        logs.write(
            db,
            alert.org_id,
            "error",
            "incidents",
            f"Incident INC-{incident.number} opened: {incident.title}",
            server_id=server_id,
            monitor_id=monitor_id,
            incident_id=incident.id,
        )
    else:
        if SEVERITY_RANK[alert.severity] > SEVERITY_RANK[incident.severity]:
            incident.severity = alert.severity
        body = alert.message if reason is None else f"{alert.message} (grouped: {reason})"
        add_event(db, incident, "alert_fired", alert_id=alert.id, body=body[:2000])
        if reason is not None:
            logs.write(
                db,
                alert.org_id,
                "info",
                "incidents",
                f"Alert grouped into INC-{incident.number}: {reason}",
                server_id=server_id,
                monitor_id=monitor_id,
                incident_id=incident.id,
                alert_id=alert.id,
            )
    alert.incident_id = incident.id
    return incident


def on_alert_resolved(db: Session, alert: Alert) -> None:
    """Log the recovery and auto-resolve the incident once none of its alerts still fire."""
    if alert.incident_id is None:
        return
    incident = db.get(Incident, alert.incident_id)
    if incident is None:
        return
    add_event(db, incident, "alert_resolved", alert_id=alert.id, body=alert.message)
    db.flush()  # write the alert's new status before counting (our sessions don't auto-flush)
    still_firing = db.scalar(
        select(func.count())
        .select_from(Alert)
        .where(Alert.incident_id == incident.id, Alert.status == "firing")
    )
    if incident.status in ACTIVE_STATUSES and incident.auto_resolve and still_firing == 0:
        incident.status = "resolved"
        incident.resolved_at = utcnow()
        add_event(db, incident, "resolved", body="All alerts recovered; resolved automatically.")
        logs.write(
            db,
            incident.org_id,
            "info",
            "incidents",
            f"Incident INC-{incident.number} resolved automatically",
            server_id=incident.server_id,
            monitor_id=incident.monitor_id,
            incident_id=incident.id,
        )
        audit.record(db, incident.org_id, "incident.auto_resolved", "incident", incident.id)


# --- Actions by people (API) ------------------------------------------------------


def list_incidents(db: Session, org_id: uuid.UUID, statuses: list[str] | None) -> list[Incident]:
    stmt = select(Incident).where(Incident.org_id == org_id)
    if statuses:
        stmt = stmt.where(Incident.status.in_(statuses))
    return list(db.scalars(stmt.order_by(Incident.created_at.desc()).limit(200)))


def get_incident(db: Session, org_id: uuid.UUID, incident_id: uuid.UUID) -> Incident:
    incident = db.scalar(
        select(Incident).where(Incident.id == incident_id, Incident.org_id == org_id)
    )
    if incident is None:
        raise NotFoundError("Incident not found.")
    return incident


def acknowledge(
    db: Session, org_id: uuid.UUID, incident_id: uuid.UUID, user_id: uuid.UUID
) -> Incident:
    """'I'm on it.' Stops nobody's alerts, but tells the team someone is handling it."""
    incident = get_incident(db, org_id, incident_id)
    if incident.status != "open":
        raise ConflictError(
            f"Only open incidents can be acknowledged (this one is {incident.status})."
        )
    incident.status = "acknowledged"
    incident.acknowledged_by = user_id
    incident.acknowledged_at = utcnow()
    add_event(db, incident, "acknowledged", actor_user_id=user_id)
    audit.record(db, org_id, "incident.acknowledged", "incident", incident.id, user_id)
    logs.write(
        db,
        org_id,
        "info",
        "incidents",
        f"Incident INC-{incident.number} acknowledged",
        incident_id=incident.id,
        user_id=user_id,
    )
    db.commit()
    return incident


def resolve(
    db: Session,
    org_id: uuid.UUID,
    incident_id: uuid.UUID,
    user_id: uuid.UUID,
    note: str | None = None,
) -> Incident:
    incident = get_incident(db, org_id, incident_id)
    if incident.status == "resolved":
        raise ConflictError("This incident is already resolved.")
    incident.status = "resolved"
    incident.resolved_by = user_id
    incident.resolved_at = utcnow()
    add_event(db, incident, "resolved", actor_user_id=user_id, body=note)
    audit.record(db, org_id, "incident.resolved", "incident", incident.id, user_id)
    logs.write(
        db,
        org_id,
        "info",
        "incidents",
        f"Incident INC-{incident.number} resolved",
        incident_id=incident.id,
        user_id=user_id,
    )
    db.commit()
    return incident


def list_events(db: Session, org_id: uuid.UUID, incident_id: uuid.UUID) -> list[IncidentEvent]:
    get_incident(db, org_id, incident_id)
    return list(
        db.scalars(
            select(IncidentEvent)
            .where(IncidentEvent.incident_id == incident_id)
            .order_by(IncidentEvent.id)
        )
    )


def list_incident_alerts(db: Session, incident_id: uuid.UUID) -> list[Alert]:
    return list(
        db.scalars(select(Alert).where(Alert.incident_id == incident_id).order_by(Alert.started_at))
    )
