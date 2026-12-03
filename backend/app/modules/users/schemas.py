"""Shapes for the current user's profile."""

import uuid

from pydantic import BaseModel

from app.modules.auth.schemas import FullName, UserOut
from app.modules.users.models import User


def user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        email=user.email,
        full_name=user.full_name,
        email_verified=user.email_verified_at is not None,
    )


class MyOrg(BaseModel):
    id: uuid.UUID
    name: str
    slug: str
    role: str


class MeResponse(UserOut):
    organizations: list[MyOrg]


class MeUpdate(BaseModel):
    full_name: FullName
