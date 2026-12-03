"""Activity log records shown to users: what happened in their organisation."""

import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Identity,
    Index,
    SmallInteger,
    String,
    Text,
    Uuid,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40, "critical": 50}
SOURCES = ("uptime", "agent", "alerts", "incidents", "system")


class LogRecord(Base):
    __tablename__ = "log_records"
    __table_args__ = (
        CheckConstraint(
            "level IN ('debug', 'info', 'warning', 'error', 'critical')", name="ck_log_level"
        ),
        Index("ix_log_records_org_time", "org_id", "created_at"),
        Index("ix_log_records_org_level_time", "org_id", "level_no", "created_at"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    level: Mapped[str] = mapped_column(String(10), nullable=False)
    # Numeric copy of level, so "warning and above" is a fast range query.
    level_no: Mapped[int] = mapped_column(SmallInteger, nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    context: Mapped[dict[str, Any] | None] = mapped_column(JSONB)  # structured details
    server_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
    monitor_id: Mapped[uuid.UUID | None] = mapped_column(Uuid, index=True)
