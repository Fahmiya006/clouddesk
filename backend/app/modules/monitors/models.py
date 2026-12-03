"""Monitors: the websites and APIs ("applications") a user registers for uptime checks.

The background checker that actually calls these URLs comes in the next phase.
"""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    ARRAY,
    BigInteger,
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    Integer,
    String,
    Text,
    Uuid,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin

ALLOWED_INTERVALS = (60, 300, 600, 1800)


class Monitor(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "monitors"
    __table_args__ = (
        CheckConstraint("type IN ('http')", name="ck_monitors_type"),
        CheckConstraint("interval_seconds IN (60, 300, 600, 1800)", name="ck_monitors_interval"),
        CheckConstraint(
            "current_status IN ('pending', 'up', 'down', 'paused')", name="ck_monitors_status"
        ),
        Index("ix_monitors_due", "is_active", "next_check_at"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    type: Mapped[str] = mapped_column(String(20), nullable=False, default="http")
    url: Mapped[str] = mapped_column(Text, nullable=False)
    method: Mapped[str] = mapped_column(String(10), nullable=False, default="GET")
    interval_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    timeout_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=10)
    # Empty list = "any 2xx is OK"
    expected_status_codes: Mapped[list[int]] = mapped_column(
        ARRAY(Integer), nullable=False, default=list
    )
    request_headers: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    current_status: Mapped[str] = mapped_column(String(20), nullable=False, default="pending")
    consecutive_failures: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    next_check_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )


class CheckResult(Base):
    """One row per HTTP check. BIGINT id because this table grows very large."""

    __tablename__ = "check_results"
    __table_args__ = (Index("ix_check_results_monitor_time", "monitor_id", "checked_at"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    monitor_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("monitors.id", ondelete="CASCADE"), nullable=False
    )
    checked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    is_up: Mapped[bool] = mapped_column(Boolean, nullable=False)
    status_code: Mapped[int | None] = mapped_column(Integer)  # NULL if no response at all
    response_time_ms: Mapped[int | None] = mapped_column(Integer)
    error: Mapped[str | None] = mapped_column(Text)  # "timeout", "connection failed", ...
    region: Mapped[str] = mapped_column(String(30), nullable=False, default="default")
