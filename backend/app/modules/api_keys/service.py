"""Creating, checking and revoking API keys.

The full key is shown to the user ONCE. We store only its SHA-256 hash, so a
database leak doesn't leak working keys.
"""

import uuid

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.core.security import generate_token, sha256_hex
from app.modules.api_keys.models import ApiKey

AGENT_KEY_PREFIX = "cd_agent_"


def create_agent_key(
    db: Session, org_id: uuid.UUID, server_id: uuid.UUID, created_by: uuid.UUID, name: str
) -> str:
    """Create an agent key for one server. Returns the raw key (caller commits)."""
    raw = generate_token(AGENT_KEY_PREFIX)
    db.add(
        ApiKey(
            org_id=org_id,
            kind="agent",
            server_id=server_id,
            created_by=created_by,
            name=name[:100],
            prefix=raw[:16],
            key_hash=sha256_hex(raw),
        )
    )
    return raw


def revoke_server_keys(db: Session, server_id: uuid.UUID) -> None:
    db.execute(
        update(ApiKey)
        .where(ApiKey.server_id == server_id, ApiKey.revoked_at.is_(None))
        .values(revoked_at=utcnow())
    )


def find_active_agent_key(db: Session, raw: str) -> ApiKey | None:
    if not raw.startswith(AGENT_KEY_PREFIX):
        return None
    key = db.scalar(select(ApiKey).where(ApiKey.key_hash == sha256_hex(raw)))
    if key is None or key.kind != "agent" or key.revoked_at is not None:
        return None
    if key.expires_at is not None and key.expires_at <= utcnow():
        return None
    return key
