"""Authentication logic: registration, password checks and refresh-token rotation."""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, UnauthorizedError
from app.core.ids import uuid7
from app.core.models import utcnow
from app.core.security import (
    DUMMY_PASSWORD_HASH,
    generate_token,
    hash_password,
    sha256_hex,
    verify_password,
)
from app.modules.audit import service as audit
from app.modules.auth.models import RefreshToken
from app.modules.auth.schemas import RegisterRequest
from app.modules.orgs import service as org_service
from app.modules.orgs.models import Organization
from app.modules.users.models import User

logger = logging.getLogger(__name__)

INVALID_LOGIN = "Invalid email or password."


def normalize_email(email: str) -> str:
    return email.strip().lower()


def get_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(
        select(User).where(User.email == normalize_email(email), User.deleted_at.is_(None))
    )


def register_user(db: Session, data: RegisterRequest) -> tuple[User, Organization]:
    """Create a user plus their personal organisation (they become its owner)."""
    if get_user_by_email(db, data.email) is not None:
        raise ConflictError("An account with this email already exists.")

    user = User(
        email=normalize_email(data.email),
        full_name=data.full_name,
        password_hash=hash_password(data.password),
    )
    db.add(user)
    db.flush()  # sends the INSERT so the user row exists for the membership

    org = org_service.create_organization(db, owner=user, name=f"{data.full_name}'s org")
    db.commit()
    audit.record(db, org.id, "auth.registered", "user", user.id, user.id)
    db.commit()
    logger.info("User registered: %s", user.id)
    return user, org


def authenticate(db: Session, email: str, password: str) -> User:
    user = get_user_by_email(db, email)
    if user is None:
        # Still run a hash check so this takes as long as a wrong password.
        verify_password(password, DUMMY_PASSWORD_HASH)
        audit.record(db, None, "auth.login_failed", "user", None, None, {"reason": "unknown"})
        db.commit()
        raise UnauthorizedError(INVALID_LOGIN)
    if not verify_password(password, user.password_hash):
        audit.record(
            db, None, "auth.login_failed", "user", user.id, user.id, {"reason": "wrong_password"}
        )
        db.commit()
        raise UnauthorizedError(INVALID_LOGIN)

    user.last_login_at = utcnow()
    audit.record(db, None, "auth.login", "user", user.id, user.id)
    db.commit()
    return user


def issue_refresh_token(
    db: Session,
    user_id: uuid.UUID,
    family_id: uuid.UUID | None = None,
    user_agent: str | None = None,
    ip_address: str | None = None,
) -> str:
    """Create a refresh token. Only its hash is stored; the raw value goes in a cookie."""
    raw = generate_token()
    db.add(
        RefreshToken(
            user_id=user_id,
            token_hash=sha256_hex(raw),
            family_id=family_id or uuid7(),
            expires_at=utcnow() + timedelta(days=get_settings().refresh_token_days),
            user_agent=(user_agent or "")[:500] or None,
            ip_address=ip_address,
        )
    )
    db.commit()
    return raw


def rotate_refresh_token(
    db: Session, raw: str, user_agent: str | None = None, ip_address: str | None = None
) -> tuple[uuid.UUID, str]:
    """Swap a valid refresh token for a new one. Each token works only once."""
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw)))
    if token is None:
        raise UnauthorizedError("Session is invalid. Please log in again.")

    if token.revoked_at is not None:
        # This token was already used. Someone may have stolen it: end the whole session.
        audit.record(db, None, "auth.token_reuse_detected", "user", token.user_id, token.user_id)
        revoke_family(db, token.family_id)
        logger.warning("Refresh token reuse detected for user %s", token.user_id)
        raise UnauthorizedError("Session is invalid. Please log in again.")

    if token.expires_at <= utcnow():
        raise UnauthorizedError("Session expired. Please log in again.")

    token.revoked_at = utcnow()
    new_raw = issue_refresh_token(db, token.user_id, token.family_id, user_agent, ip_address)
    return token.user_id, new_raw


def revoke_family(db: Session, family_id: uuid.UUID) -> None:
    db.execute(
        update(RefreshToken)
        .where(RefreshToken.family_id == family_id, RefreshToken.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )
    db.commit()


def logout(db: Session, raw: str | None) -> None:
    """Revoke the session that this refresh token belongs to."""
    if not raw:
        return
    token = db.scalar(select(RefreshToken).where(RefreshToken.token_hash == sha256_hex(raw)))
    if token is not None:
        audit.record(db, None, "auth.logout", "user", token.user_id, token.user_id)
        revoke_family(db, token.family_id)
