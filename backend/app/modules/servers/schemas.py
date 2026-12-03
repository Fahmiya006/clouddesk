"""Shapes for servers."""

import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

from app.core.schemas import ORMModel

ServerName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
Tag = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=1, max_length=50, pattern=r"^[\w.-]+$"),
]


class ServerCreate(BaseModel):
    name: ServerName
    tags: Annotated[list[Tag], Field(max_length=20)] = []


class ServerUpdate(BaseModel):
    """PATCH: every field optional; only the fields you send are changed."""

    name: ServerName | None = None
    tags: Annotated[list[Tag], Field(max_length=20)] | None = None


class ServerOut(ORMModel):
    id: uuid.UUID
    name: str
    hostname: str | None
    os: str | None
    agent_version: str | None
    tags: list[str]
    status: str
    last_seen_at: datetime | None
    created_at: datetime
    updated_at: datetime


class AgentKeyOut(BaseModel):
    agent_key: str = Field(description="Shown only once. Store it in the agent's config.")


class ServerCreatedOut(BaseModel):
    server: ServerOut
    agent_key: str = Field(description="Shown only once. Store it in the agent's config.")
