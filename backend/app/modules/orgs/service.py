"""Organisation and membership logic, including the role rules.

Role rules:
- Only owners can create other owners or change/remove an owner.
- An organisation must always keep at least one owner.
"""

import re
import secrets
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, ForbiddenError, NotFoundError
from app.core.models import utcnow
from app.modules.audit import service as audit
from app.modules.orgs.models import Membership, Organization, Role
from app.modules.users.models import User


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return slug[:60] or "org"


def _unique_slug(db: Session, name: str) -> str:
    base = _slugify(name)
    slug = base
    while db.scalar(select(Organization.id).where(Organization.slug == slug)) is not None:
        slug = f"{base}-{secrets.token_hex(3)}"
    return slug


def create_organization(db: Session, owner: User, name: str) -> Organization:
    """Create an org and make `owner` its owner. The caller commits."""
    org = Organization(name=name, slug=_unique_slug(db, name))
    db.add(org)
    db.flush()
    db.add(Membership(org_id=org.id, user_id=owner.id, role=Role.OWNER))
    db.flush()
    return org


def get_membership(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> Membership | None:
    """The user's membership in an active (not deleted) org, or None."""
    return db.scalar(
        select(Membership)
        .join(Organization, Organization.id == Membership.org_id)
        .where(
            Membership.org_id == org_id,
            Membership.user_id == user_id,
            Organization.deleted_at.is_(None),
        )
    )


def list_user_memberships(db: Session, user_id: uuid.UUID) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership)
            .join(Organization, Organization.id == Membership.org_id)
            .where(Membership.user_id == user_id, Organization.deleted_at.is_(None))
            .order_by(Organization.created_at)
        )
    )


def rename_organization(
    db: Session, org: Organization, name: str, actor_id: uuid.UUID | None = None
) -> Organization:
    audit.record(
        db, org.id, "org.renamed", "organization", org.id, actor_id, {"from": org.name, "to": name}
    )
    org.name = name
    db.commit()
    return org


def delete_organization(db: Session, org: Organization, actor_id: uuid.UUID | None = None) -> None:
    """Soft delete: hidden everywhere, but recoverable by an operator."""
    audit.record(db, org.id, "org.deleted", "organization", org.id, actor_id)
    org.deleted_at = utcnow()
    db.commit()


# --- Members -------------------------------------------------------------------


def list_members(db: Session, org_id: uuid.UUID) -> list[Membership]:
    return list(
        db.scalars(
            select(Membership).where(Membership.org_id == org_id).order_by(Membership.created_at)
        )
    )


def _count_owners(db: Session, org_id: uuid.UUID) -> int:
    return db.scalar(
        select(func.count())
        .select_from(Membership)
        .where(Membership.org_id == org_id, Membership.role == Role.OWNER)
    )


def _get_member(db: Session, org_id: uuid.UUID, user_id: uuid.UUID) -> Membership:
    member = db.scalar(
        select(Membership).where(Membership.org_id == org_id, Membership.user_id == user_id)
    )
    if member is None:
        raise NotFoundError("Member not found.")
    return member


def _require_owner_for(actor: Membership, *roles: str) -> None:
    if Role.OWNER in roles and actor.role != Role.OWNER:
        raise ForbiddenError("Only an owner can grant or change the owner role.")


def add_member(db: Session, actor: Membership, email: str, role: Role) -> Membership:
    """Add an existing CloudDesk user to the org. (Email invitations come later.)"""
    _require_owner_for(actor, role)
    user = db.scalar(
        select(User).where(User.email == email.strip().lower(), User.deleted_at.is_(None))
    )
    if user is None:
        raise NotFoundError("No CloudDesk account uses that email. Ask them to sign up first.")
    if get_membership(db, actor.org_id, user.id) is not None:
        raise ConflictError("This user is already a member.")

    member = Membership(org_id=actor.org_id, user_id=user.id, role=role)
    db.add(member)
    audit.record(db, actor.org_id, "member.added", "user", user.id, actor.user_id, {"role": role})
    db.commit()
    db.refresh(member)
    return member


def change_role(db: Session, actor: Membership, user_id: uuid.UUID, role: Role) -> Membership:
    member = _get_member(db, actor.org_id, user_id)
    _require_owner_for(actor, member.role, role)
    if member.role == Role.OWNER and role != Role.OWNER and _count_owners(db, actor.org_id) == 1:
        raise ConflictError("An organisation must keep at least one owner.")
    audit.record(
        db,
        actor.org_id,
        "member.role_changed",
        "user",
        user_id,
        actor.user_id,
        {"from": member.role, "to": role},
    )
    member.role = role
    db.commit()
    return member


def remove_member(db: Session, actor: Membership, user_id: uuid.UUID) -> None:
    member = _get_member(db, actor.org_id, user_id)
    is_self = member.user_id == actor.user_id
    if not is_self:
        if actor.role not in (Role.OWNER, Role.ADMIN):
            raise ForbiddenError("You don't have permission to remove members.")
        _require_owner_for(actor, member.role)
    if member.role == Role.OWNER and _count_owners(db, actor.org_id) == 1:
        raise ConflictError("An organisation must keep at least one owner.")
    audit.record(
        db,
        actor.org_id,
        "member.left" if is_self else "member.removed",
        "user",
        user_id,
        actor.user_id,
    )
    db.delete(member)
    db.commit()
