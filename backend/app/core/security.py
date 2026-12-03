"""Security helpers: password hashing, access tokens and random secrets.

- Passwords use Argon2, a deliberately SLOW hash, so stolen hashes are hard to crack.
- Random tokens/keys use SHA-256, a FAST hash. That's safe because they are long
  and random (impossible to guess), and fast lookups matter on every request.
"""

import hashlib
import secrets
import uuid
from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings
from app.core.models import utcnow

_password_hasher = PasswordHasher()
JWT_ALGORITHM = "HS256"


# --- Passwords ---------------------------------------------------------------


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except (VerificationError, InvalidHashError):
        return False


# A valid hash of a random password, used to make "unknown email" logins take as
# long as "wrong password" logins, so attackers can't tell which emails exist.
DUMMY_PASSWORD_HASH = hash_password(secrets.token_urlsafe(16))


# --- Access tokens (JWT) -------------------------------------------------------


def create_access_token(user_id: uuid.UUID) -> str:
    settings = get_settings()
    now = utcnow()
    payload = {
        "sub": str(user_id),  # "subject": who the token is about
        "iat": now,  # issued at
        "exp": now + timedelta(minutes=settings.access_token_minutes),  # expires
        "type": "access",
    }
    return jwt.encode(payload, settings.jwt_secret_key.get_secret_value(), JWT_ALGORITHM)


def decode_access_token(token: str) -> uuid.UUID | None:
    """Return the user ID if the token is valid and not expired, else None."""
    settings = get_settings()
    try:
        payload = jwt.decode(
            token, settings.jwt_secret_key.get_secret_value(), algorithms=[JWT_ALGORITHM]
        )
        if payload.get("type") != "access":
            return None
        return uuid.UUID(payload["sub"])
    except (jwt.PyJWTError, KeyError, ValueError):
        return None


# --- Random secrets (refresh tokens, API keys) ---------------------------------


def generate_token(prefix: str = "") -> str:
    """A long, unguessable random string, e.g. for refresh tokens and API keys."""
    return prefix + secrets.token_urlsafe(32)


def sha256_hex(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()
