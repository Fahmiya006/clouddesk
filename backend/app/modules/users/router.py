"""Endpoints about the logged-in user: GET /me and PATCH /me."""

from fastapi import APIRouter

from app.modules.auth.dependencies import CurrentUser, DbSession
from app.modules.orgs import service as org_service
from app.modules.users.schemas import MeResponse, MeUpdate, MyOrg, user_out

router = APIRouter(prefix="/me", tags=["me"])


def _me(db, user) -> MeResponse:
    orgs = [
        MyOrg(id=m.organization.id, name=m.organization.name, slug=m.organization.slug, role=m.role)
        for m in org_service.list_user_memberships(db, user.id)
    ]
    return MeResponse(**user_out(user).model_dump(), organizations=orgs)


@router.get("", response_model=MeResponse)
def get_me(user: CurrentUser, db: DbSession) -> MeResponse:
    return _me(db, user)


@router.patch("", response_model=MeResponse)
def update_me(data: MeUpdate, user: CurrentUser, db: DbSession) -> MeResponse:
    user.full_name = data.full_name
    db.commit()
    return _me(db, user)
