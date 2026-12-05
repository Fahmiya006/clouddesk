"""Role-based access control (RBAC) for organisation endpoints.

Every org-scoped route uses require_role(...). It:
1. finds the logged-in user,
2. loads their membership for the org_id in the URL,
3. returns 404 if they're not a member (we don't even reveal the org exists),
4. returns 403 if their role is too low.
"""

import uuid
from collections.abc import Callable
from typing import Annotated

from fastapi import Depends, Path, Request

from app.core.database import SessionLocal
from app.core.exceptions import ForbiddenError, NotFoundError
from app.modules.auth.dependencies import CurrentUser, DbSession, user_from_request
from app.modules.orgs import service
from app.modules.orgs.models import ROLE_RANK, Membership, Role


def check_membership(db, org_id: uuid.UUID, user_id: uuid.UUID, minimum: Role) -> Membership:
    membership = service.get_membership(db, org_id, user_id)
    if membership is None:
        raise NotFoundError("Organization not found.")
    if ROLE_RANK[Role(membership.role)] < ROLE_RANK[minimum]:
        raise ForbiddenError(f"This action requires the '{minimum}' role or higher.")
    return membership


def require_role(minimum: Role, *, short_session: bool = False) -> Callable[..., Membership]:
    """short_session=True is for long-lived responses (the live event stream): the
    check uses its own database session and closes it straight away, instead of holding
    a pooled connection for as long as the browser stays connected."""
    if short_session:

        def dependency(org_id: Annotated[uuid.UUID, Path()], request: Request) -> Membership:
            with SessionLocal() as db:
                user = user_from_request(request, db)
                return check_membership(db, org_id, user.id, minimum)

        return dependency

    def dependency(
        org_id: Annotated[uuid.UUID, Path()], user: CurrentUser, db: DbSession
    ) -> Membership:
        return check_membership(db, org_id, user.id, minimum)

    return dependency


# Ready-made dependencies for routes, e.g.  member: MemberAccess
ViewerAccess = Annotated[Membership, Depends(require_role(Role.VIEWER))]
MemberAccess = Annotated[Membership, Depends(require_role(Role.MEMBER))]
AdminAccess = Annotated[Membership, Depends(require_role(Role.ADMIN))]
OwnerAccess = Annotated[Membership, Depends(require_role(Role.OWNER))]
# Same check as ViewerAccess, for responses that stay open (live stream).
LiveViewerAccess = Annotated[Membership, Depends(require_role(Role.VIEWER, short_session=True))]
