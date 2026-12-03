"""Request and response shapes for authentication."""

import uuid
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, StringConstraints

from app.core.schemas import ORMModel

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Long passwords are hard to guess. max_length stops people sending megabytes to hash.
Password = Annotated[str, Field(min_length=10, max_length=128)]


class RegisterRequest(BaseModel):
    full_name: FullName
    email: EmailStr
    password: Password


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[str, Field(min_length=1, max_length=128)]


class UserOut(ORMModel):
    id: uuid.UUID
    email: str
    full_name: str
    email_verified: bool


class OrgSummary(ORMModel):
    id: uuid.UUID
    name: str
    slug: str


class RegisterResponse(BaseModel):
    user: UserOut
    organization: OrgSummary


class LoginResponse(BaseModel):
    user: UserOut
