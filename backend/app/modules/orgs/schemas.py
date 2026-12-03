"""Shapes for organisations and members."""

import uuid
from datetime import datetime

from pydantic import BaseModel, EmailStr

from app.core.schemas import ORMModel, SafeName
from app.modules.orgs.models import Role

OrgName = SafeName


class OrgCreate(BaseModel):
    name: OrgName


class OrgUpdate(BaseModel):
    name: OrgName


class OrgOut(ORMModel):
    id: uuid.UUID
    name: str
    slug: str
    plan: str
    created_at: datetime


class OrgWithRole(OrgOut):
    role: Role  # the caller's role in this org


class MemberOut(BaseModel):
    user_id: uuid.UUID
    email: str
    full_name: str
    role: Role
    joined_at: datetime


class MemberAdd(BaseModel):
    email: EmailStr
    role: Role = Role.MEMBER


class MemberRoleUpdate(BaseModel):
    role: Role
