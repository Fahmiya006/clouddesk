"""Alert rules ("if CPU > 90% for 5 min, alert") and alerts (each time a rule fires)."""

import uuid
from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    Uuid,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base
from app.core.models import TimestampMixin, UUIDPrimaryKeyMixin

SERVER_METRICS = ("cpu_percent", "memory_percent", "disk_percent", "server_offline")
MONITOR_METRICS = ("status_down", "response_time_ms")
THRESHOLD_METRICS = ("cpu_percent", "memory_percent", "disk_percent", "response_time_ms")
SEVERITIES = ("info", "warning", "critical")


class AlertRule(UUIDPrimaryKeyMixin, TimestampMixin, Base):
    __tablename__ = "alert_rules"
    __table_args__ = (
        CheckConstraint("target_type IN ('monitor', 'server')", name="ck_alert_rules_target"),
        # Exactly one target, matching target_type: the database enforces it.
        CheckConstraint(
            "(target_type = 'monitor' AND monitor_id IS NOT NULL AND server_id IS NULL) OR "
            "(target_type = 'server' AND server_id IS NOT NULL AND monitor_id IS NULL)",
            name="ck_alert_rules_one_target",
        ),
        CheckConstraint("operator IN ('gt', 'gte', 'lt', 'lte')", name="ck_alert_rules_operator"),
        CheckConstraint(
            "aggregation IN ('avg', 'max', 'min', 'last')", name="ck_alert_rules_aggregation"
        ),
        CheckConstraint(
            "severity IN ('info', 'warning', 'critical')", name="ck_alert_rules_severity"
        ),
        CheckConstraint("state IN ('ok', 'pending', 'firing')", name="ck_alert_rules_state"),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    target_type: Mapped[str] = mapped_column(String(10), nullable=False)
    monitor_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("monitors.id", ondelete="CASCADE"), index=True
    )
    server_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("servers.id", ondelete="CASCADE"), index=True
    )
    metric: Mapped[str] = mapped_column(String(30), nullable=False)
    operator: Mapped[str] = mapped_column(String(5), nullable=False, default="gt")
    threshold: Mapped[float | None] = mapped_column(Float)  # NULL for yes/no metrics
    aggregation: Mapped[str] = mapped_column(String(5), nullable=False, default="avg")
    window_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=300)
    for_seconds: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    severity: Mapped[str] = mapped_column(String(10), nullable=False)
    is_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    muted_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    state: Mapped[str] = mapped_column(String(10), nullable=False, default="ok")
    state_changed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_evaluated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_value: Mapped[float | None] = mapped_column(Float)
    created_by: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("users.id", ondelete="SET NULL")
    )


class Alert(UUIDPrimaryKeyMixin, Base):
    """One row each time a rule fires. Kept forever as alert history."""

    __tablename__ = "alerts"
    __table_args__ = (
        CheckConstraint("status IN ('firing', 'resolved')", name="ck_alerts_status"),
        Index("ix_alerts_org_status_started", "org_id", "status", "started_at"),
        # Duplicate protection in the database itself: a rule can have only ONE firing alert.
        Index(
            "uq_alerts_one_firing_per_rule",
            "rule_id",
            unique=True,
            postgresql_where=text("status = 'firing'"),
        ),
    )

    org_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("organizations.id", ondelete="CASCADE"), nullable=False
    )
    rule_id: Mapped[uuid.UUID] = mapped_column(
        Uuid, ForeignKey("alert_rules.id", ondelete="CASCADE"), nullable=False, index=True
    )
    incident_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid, ForeignKey("incidents.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(10), nullable=False)
    severity: Mapped[str] = mapped_column(String(10), nullable=False)  # copied from the rule
    triggered_value: Mapped[float | None] = mapped_column(Float)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
