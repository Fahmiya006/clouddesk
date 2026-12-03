"""Alert rule and alert history endpoints."""

import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, status

from app.core.pagination import Page, PageParams, page_params
from app.modules.alerts import service
from app.modules.alerts.schemas import (
    AlertOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
    MuteRequest,
)
from app.modules.auth.dependencies import DbSession
from app.modules.orgs.dependencies import MemberAccess, ViewerAccess

rules_router = APIRouter(prefix="/orgs/{org_id}/alert-rules", tags=["alerts"])
alerts_router = APIRouter(prefix="/orgs/{org_id}/alerts", tags=["alerts"])


@rules_router.get("", response_model=Page[AlertRuleOut])
def list_rules(
    access: ViewerAccess,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    monitor_id: uuid.UUID | None = None,
    server_id: uuid.UUID | None = None,
):
    return service.list_rules(db, access.org_id, params, monitor_id, server_id)


@rules_router.post("", response_model=AlertRuleOut, status_code=status.HTTP_201_CREATED)
def create_rule(data: AlertRuleCreate, access: MemberAccess, db: DbSession):
    return service.create_rule(db, access.org_id, access.user_id, data)


@rules_router.get("/{rule_id}", response_model=AlertRuleOut)
def get_rule(rule_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    return service.get_rule(db, access.org_id, rule_id)


@rules_router.patch("/{rule_id}", response_model=AlertRuleOut)
def update_rule(rule_id: uuid.UUID, data: AlertRuleUpdate, access: MemberAccess, db: DbSession):
    return service.update_rule(db, access.org_id, rule_id, access.user_id, data)


@rules_router.delete("/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(rule_id: uuid.UUID, access: MemberAccess, db: DbSession) -> None:
    service.delete_rule(db, access.org_id, rule_id, access.user_id)


@rules_router.post("/{rule_id}/mute", response_model=AlertRuleOut)
def mute_rule(rule_id: uuid.UUID, data: MuteRequest, access: MemberAccess, db: DbSession):
    return service.set_mute(db, access.org_id, rule_id, access.user_id, data.until)


@rules_router.post("/{rule_id}/unmute", response_model=AlertRuleOut)
def unmute_rule(rule_id: uuid.UUID, access: MemberAccess, db: DbSession):
    return service.set_mute(db, access.org_id, rule_id, access.user_id, None)


@alerts_router.get("", response_model=Page[AlertOut])
def list_alerts(
    access: ViewerAccess,
    db: DbSession,
    params: Annotated[PageParams, Depends(page_params)],
    status_filter: Annotated[Literal["firing", "resolved"] | None, Query(alias="status")] = None,
    severity: Literal["info", "warning", "critical"] | None = None,
    rule_id: uuid.UUID | None = None,
):
    """Alert history, newest first."""
    return service.list_alerts(db, access.org_id, params, status_filter, severity, rule_id)


@alerts_router.get("/{alert_id}", response_model=AlertOut)
def get_alert(alert_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    return service.get_alert(db, access.org_id, alert_id)
