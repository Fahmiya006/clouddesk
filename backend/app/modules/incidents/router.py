"""Incident endpoints: list, details, timeline, acknowledge, resolve."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query

from app.core.exceptions import AppError
from app.modules.alerts.schemas import AlertOut
from app.modules.auth.dependencies import DbSession
from app.modules.incidents import service
from app.modules.incidents.schemas import (
    IncidentDetail,
    IncidentEventOut,
    IncidentOut,
    ResolveRequest,
)
from app.modules.orgs.dependencies import MemberAccess, ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/incidents", tags=["incidents"])
VALID_STATUSES = {"open", "acknowledged", "resolved"}


@router.get("", response_model=list[IncidentOut])
def list_incidents(
    access: ViewerAccess,
    db: DbSession,
    status: Annotated[str | None, Query(description="e.g. open,acknowledged")] = None,
):
    statuses = [s.strip() for s in status.split(",")] if status else None
    if statuses and not set(statuses) <= VALID_STATUSES:
        raise AppError("status must be open, acknowledged and/or resolved.")
    return service.list_incidents(db, access.org_id, statuses)


@router.get("/{incident_id}", response_model=IncidentDetail)
def get_incident(incident_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    incident = service.get_incident(db, access.org_id, incident_id)
    alerts = [AlertOut.model_validate(a) for a in service.list_incident_alerts(db, incident.id)]
    trigger = min(alerts, key=lambda a: (a.started_at, str(a.id)), default=None)
    return IncidentDetail(
        **IncidentOut.model_validate(incident).model_dump(),
        alerts=alerts,
        trigger_alert_id=trigger.id if trigger else None,
    )


@router.get("/{incident_id}/events", response_model=list[IncidentEventOut])
def list_events(incident_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    return service.list_events(db, access.org_id, incident_id)


@router.post("/{incident_id}/acknowledge", response_model=IncidentOut)
def acknowledge(incident_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.acknowledge(db, access.org_id, incident_id, access.user_id)


@router.post("/{incident_id}/resolve", response_model=IncidentOut)
def resolve(
    incident_id: uuid.UUID, access: MemberAccess, db: DbSession, data: ResolveRequest | None = None
):
    note = data.note if data else None
    return service.resolve(db, access.org_id, incident_id, access.user_id, note)
