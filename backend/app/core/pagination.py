"""Cursor pagination, as described in API_DESIGN.md.

Lists are ordered by ID (UUIDv7, so oldest first). The cursor is simply the
last ID of the current page; the next page asks for "IDs after this one".
"""

import uuid
from typing import Annotated

from fastapi import Query
from pydantic import BaseModel
from sqlalchemy import Select
from sqlalchemy.orm import Session


class Page[T](BaseModel):
    items: list[T]
    next_cursor: str | None
    has_more: bool


class PageParams(BaseModel):
    limit: int
    cursor: uuid.UUID | None


def page_params(
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    cursor: Annotated[uuid.UUID | None, Query()] = None,
) -> PageParams:
    return PageParams(limit=limit, cursor=cursor)


def paginate(db: Session, stmt: Select, id_column, params: PageParams) -> dict:
    """Run a SELECT with cursor pagination. Returns a dict matching Page."""
    if params.cursor is not None:
        stmt = stmt.where(id_column > params.cursor)
    rows = list(db.scalars(stmt.order_by(id_column).limit(params.limit + 1)))
    has_more = len(rows) > params.limit  # we fetched one extra row to find out
    items = rows[: params.limit]
    next_cursor = str(items[-1].id) if has_more else None
    return {"items": items, "next_cursor": next_cursor, "has_more": has_more}
