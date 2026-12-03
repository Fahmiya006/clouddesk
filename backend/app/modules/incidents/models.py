"""Incidents (a problem being handled) and their timeline of events."""

import uuid
from datetime import datetime

from sqlalchemy import (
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
    UniqueConstraint,
    Uuid,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin


class Incident(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "incidents"
    __table_args__ = (
        UniqueConstraint("org_id", "number", name="uq_incidents_org_number"),
        CheckConstraint(
            "status IN ('open', 'acknowledged', 'resolved')", name="ck_incidents_status"
        ),
        Index("ix_incidents_org_status_created", "org_id", "status", "created_at"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    number: Mapped[int] = mapped_column(Integer, nullable=False)  # "INC-42" per org
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    status: Mapped[str] = mapped_column(String(15), nullable=False, default="open")
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    monitor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("monitors.id", ondelete="SET NULL"), index=True
    )
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("servers.id", ondelete="SET NULL"), index=True
    )
    acknowledged_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )
    acknowledged_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    resolved_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )  # NULL + resolved_at set = resolved automatically
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    auto_resolve: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)


class IncidentEvent(Base):
    """Append-only timeline: we add rows, never change them, so history is never lost."""

    __tablename__ = "incident_events"
    __table_args__ = (
        CheckConstraint(
            "type IN ('created', 'alert_fired', 'alert_resolved', 'acknowledged', "
            "'resolved', 'reopened', 'notified')",
            name="ck_incident_events_type",
        ),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    incident_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("incidents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    type: Mapped[str] = mapped_column(String(20), nullable=False)
    actor_user_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )  # NULL = done by the system
    alert_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("alerts.id", ondelete="SET NULL")
    )
    body: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
