"""Organisation and member endpoints."""

import uuid

from fastapi import APIRouter, status

from app.modules.auth.dependencies import CurrentUser, DbSession
from app.modules.orgs import service
from app.modules.orgs.dependencies import AdminAccess, OwnerAccess, ViewerAccess
from app.modules.orgs.models import Membership
from app.modules.orgs.schemas import (
    MemberAdd,
    MemberOut,
    MemberRoleUpdate,
    OrgCreate,
    OrgOut,
    OrgUpdate,
    OrgWithRole,
)

router = APIRouter(prefix="/orgs", tags=["organizations"])


def _member_out(m: Membership) -> MemberOut:
    return MemberOut(
        user_id=m.user_id,
        email=m.user.email,
        full_name=m.user.full_name,
        role=m.role,
        joined_at=m.created_at,
    )


def _org_with_role(m: Membership) -> OrgWithRole:
    return OrgWithRole(**OrgOut.model_validate(m.organization).model_dump(), role=m.role)


@router.post("", response_model=OrgWithRole, status_code=status.HTTP_201_CREATED)
def create_org(data: OrgCreate, user: CurrentUser, db: DbSession) -> OrgWithRole:
    org = service.create_organization(db, owner=user, name=data.name)
    db.commit()
    return _org_with_role(service.get_membership(db, org.id, user.id))


@router.get("/{org_id}", response_model=OrgWithRole)
def get_org(membership: ViewerAccess) -> OrgWithRole:
    return _org_with_role(membership)


@router.patch("/{org_id}", response_model=OrgWithRole)
def update_org(data: OrgUpdate, membership: AdminAccess, db: DbSession) -> OrgWithRole:
    service.rename_organization(db, membership.organization, data.name, membership.user_id)
    return _org_with_role(membership)


@router.delete("/{org_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_org(membership: OwnerAccess, db: DbSession) -> None:
    service.delete_organization(db, membership.organization, membership.user_id)


@router.get("/{org_id}/members", response_model=list[MemberOut])
def list_members(membership: ViewerAccess, db: DbSession) -> list[MemberOut]:
    return [_member_out(m) for m in service.list_members(db, membership.org_id)]


@router.post("/{org_id}/members", response_model=MemberOut, status_code=status.HTTP_201_CREATED)
def add_member(data: MemberAdd, membership: AdminAccess, db: DbSession) -> MemberOut:
    return _member_out(service.add_member(db, membership, data.email, data.role))


@router.patch("/{org_id}/members/{user_id}", response_model=MemberOut)
def change_member_role(
    user_id: uuid.UUID, data: MemberRoleUpdate, membership: AdminAccess, db: DbSession
) -> MemberOut:
    return _member_out(service.change_role(db, membership, user_id, data.role))


@router.delete("/{org_id}/members/{user_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_member(user_id: uuid.UUID, membership: ViewerAccess, db: DbSession) -> None:
    # Any member may remove themselves (leave); the service checks admin rights otherwise.
    service.remove_member(db, membership, user_id)
