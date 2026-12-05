"""FastAPI dependency that answers "who is calling?" for protected endpoints."""

from typing import Annotated

from fastapi import Depends, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.exceptions import UnauthorizedError
from app.core.security import decode_access_token
from app.modules.auth.cookies import ACCESS_COOKIE
from app.modules.users.models import User


def user_from_request(request: Request, db: Session) -> User:
    """The user whose signed access-token cookie came with this request, or 401."""
    token = request.cookies.get(ACCESS_COOKIE)
    user_id = decode_access_token(token) if token else None
    if user_id is None:
        raise UnauthorizedError("Not logged in or session expired.")

    user = db.scalar(select(User).where(User.id == user_id, User.deleted_at.is_(None)))
    if user is None:
        raise UnauthorizedError("Not logged in or session expired.")
    return user


def get_current_user(request: Request, db: Annotated[Session, Depends(get_db)]) -> User:
    return user_from_request(request, db)


CurrentUser = Annotated[User, Depends(get_current_user)]
DbSession = Annotated[Session, Depends(get_db)]
