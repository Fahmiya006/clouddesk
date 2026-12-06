"""Move an organisation to another plan by hand (e.g. after a customer pays).

    python -m app.scripts.set_plan <org-slug> <free|pro|business>

Locally:     cd backend && .venv/bin/python -m app.scripts.set_plan acme-cloud pro
"""

import sys

from sqlalchemy import select

import app.models  # noqa: F401  (registers all tables)
from app.core.database import SessionLocal
from app.core.exceptions import AppError
from app.modules.billing.plans import PLANS
from app.modules.billing.service import set_plan
from app.modules.orgs.models import Organization


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print(__doc__.strip())
        return 2
    slug, plan_id = argv
    if plan_id not in PLANS:
        print(f"Unknown plan '{plan_id}'. Choose one of: {', '.join(PLANS)}")
        return 2
    with SessionLocal() as db:
        org = db.scalar(
            select(Organization).where(Organization.slug == slug, Organization.deleted_at.is_(None))
        )
        if org is None:
            print(f"No organisation with slug '{slug}'.")
            return 1
        try:
            set_plan(db, org, plan_id, user_id=None)
        except AppError as exc:
            print(exc.message)
            return 1
        print(f"{org.name} is now on the {PLANS[plan_id].name} plan.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
