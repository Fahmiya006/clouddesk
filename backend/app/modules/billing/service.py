"""Plan limits and plan changes. Every function is scoped to one org."""

import uuid
from dataclasses import asdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, ConflictError, ForbiddenError, ValidationAppError
from app.modules.audit import service as audit
from app.modules.billing.plans import PLANS, get_plan
from app.modules.billing.schemas import BillingOut, PlanOut, UsageOut
from app.modules.orgs.models import Organization
from app.modules.servers.models import Server


class PlanLimitError(AppError):
    """The org's plan does not allow any more of something (e.g. servers)."""

    status_code = 402  # Payment Required: upgrading the plan fixes it
    code = "plan_limit_reached"


def count_servers(db: Session, org_id: uuid.UUID) -> int:
    return db.scalar(select(func.count()).select_from(Server).where(Server.org_id == org_id)) or 0


def ensure_can_add_server(db: Session, org_id: uuid.UUID) -> None:
    """Raise PlanLimitError if the org already has as many servers as its plan allows.

    The org row is locked first, so two "Add server" clicks at the same moment
    can't both slip under the limit. The lock is released when the caller commits.
    """
    org = db.scalar(select(Organization).where(Organization.id == org_id).with_for_update())
    plan = get_plan(org.plan if org else None)
    used = count_servers(db, org_id)
    if used >= plan.max_servers:
        raise PlanLimitError(
            f"Your {plan.name} plan includes up to {plan.max_servers} servers and you are "
            f"using {used}. Upgrade your plan to add more.",
            details=[{"limit": plan.max_servers, "used": used, "plan": plan.id}],
        )


def plan_changes_allowed() -> bool:
    settings = get_settings()
    if settings.billing_self_serve is not None:
        return settings.billing_self_serve
    return settings.environment != "production"


def _plan_out(plan) -> PlanOut:
    return PlanOut(**asdict(plan))


def billing_overview(db: Session, org: Organization) -> BillingOut:
    plan = get_plan(org.plan)
    return BillingOut(
        plan=_plan_out(plan),
        usage=UsageOut(servers=count_servers(db, org.id), max_servers=plan.max_servers),
        plans=[_plan_out(p) for p in PLANS.values()],
        can_change_plan=plan_changes_allowed(),
        contact_email=get_settings().billing_contact_email,
    )


def set_plan(db: Session, org: Organization, plan_id: str, user_id: uuid.UUID | None) -> None:
    """Move an org to another plan. Refuses a downgrade that would leave it over the limit."""
    if plan_id not in PLANS:
        raise ValidationAppError(f"Unknown plan '{plan_id}'.")
    new = PLANS[plan_id]
    used = count_servers(db, org.id)
    if used > new.max_servers:
        raise ConflictError(
            f"The {new.name} plan allows {new.max_servers} servers but this organisation has "
            f"{used}. Remove {used - new.max_servers} first."
        )
    old = org.plan
    org.plan = new.id
    audit.record(
        db, org.id, "org.plan_changed", "organization", org.id, user_id, {"from": old, "to": new.id}
    )
    db.commit()


def change_plan_from_dashboard(
    db: Session, org: Organization, plan_id: str, user_id: uuid.UUID
) -> None:
    if not plan_changes_allowed():
        raise ForbiddenError("Plan changes aren't self-serve yet. Contact us to upgrade.")
    set_plan(db, org, plan_id, user_id)
