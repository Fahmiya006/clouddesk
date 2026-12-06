"""Plan and usage endpoints: /orgs/{org_id}/billing."""

from fastapi import APIRouter

from app.modules.auth.dependencies import DbSession
from app.modules.billing import service
from app.modules.billing.schemas import BillingOut, PlanChange
from app.modules.orgs.dependencies import OwnerAccess, ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/billing", tags=["billing"])


@router.get("", response_model=BillingOut)
def get_billing(membership: ViewerAccess, db: DbSession) -> BillingOut:
    """The org's plan, how much of it is used, and every plan on offer."""
    return service.billing_overview(db, membership.organization)


@router.put("/plan", response_model=BillingOut)
def change_plan(data: PlanChange, membership: OwnerAccess, db: DbSession) -> BillingOut:
    """Owner only. Switches plan directly while no payment provider is connected
    (development by default, see BILLING_SELF_SERVE)."""
    service.change_plan_from_dashboard(db, membership.organization, data.plan, membership.user_id)
    return service.billing_overview(db, membership.organization)
