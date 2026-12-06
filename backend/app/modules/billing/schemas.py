"""Shapes for plans and usage."""

from pydantic import BaseModel


class PlanOut(BaseModel):
    id: str
    name: str
    price_per_month: int
    max_servers: int
    description: str


class UsageOut(BaseModel):
    servers: int
    max_servers: int


class BillingOut(BaseModel):
    plan: PlanOut
    usage: UsageOut
    plans: list[PlanOut]
    # True when an owner can switch plans straight from the dashboard (no payment
    # provider is connected yet, so this is only on outside production).
    can_change_plan: bool
    # Where to ask for an upgrade when can_change_plan is False. Empty = not set.
    contact_email: str


class PlanChange(BaseModel):
    plan: str
