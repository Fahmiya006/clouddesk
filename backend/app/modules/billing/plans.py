"""The plans CloudDesk sells, and what each one allows.

Change limits or prices here: the API, the dashboard and the landing page all
read them from this one list (the landing page keeps a copy in
frontend/src/lib/plans.ts, so update both).
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Plan:
    id: str
    name: str
    price_per_month: int  # US dollars, 0 = free
    max_servers: int
    description: str


PLANS: dict[str, Plan] = {
    plan.id: plan
    for plan in (
        Plan("free", "Free", 0, 3, "For side projects and trying CloudDesk out."),
        Plan("pro", "Pro", 19, 25, "For small teams running production workloads."),
        Plan("business", "Business", 79, 100, "For growing fleets that need room to scale."),
    )
}

DEFAULT_PLAN = "free"


def get_plan(plan_id: str | None) -> Plan:
    """The plan with this id. Unknown or empty ids fall back to Free, so an org
    with a typo in its plan column is never given unlimited servers."""
    return PLANS.get(plan_id or DEFAULT_PLAN, PLANS[DEFAULT_PLAN])
