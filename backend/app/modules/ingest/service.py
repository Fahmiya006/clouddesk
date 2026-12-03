"""Stores data sent by agents."""

from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError
from app.core.models import utcnow
from app.modules.ingest.schemas import Heartbeat, MetricsBatch
from app.modules.servers.models import IngestBatch, MetricPoint, Server

MAX_FUTURE_SKEW = timedelta(minutes=10)


class InvalidTimestampError(AppError):
    status_code = 422
    code = "validation_error"


def _mark_seen(server: Server) -> None:
    server.last_seen_at = utcnow()
    server.status = "online"


def record_heartbeat(db: Session, server: Server, data: Heartbeat) -> None:
    server.hostname = data.hostname
    server.os = data.os
    server.agent_version = data.agent_version
    _mark_seen(server)
    db.commit()


def record_metrics(db: Session, server: Server, batch: MetricsBatch) -> int:
    """Save a batch of points. Returns how many were stored (0 for a repeated batch)."""
    limit = utcnow() + MAX_FUTURE_SKEW
    bad = [i for i, p in enumerate(batch.points) if p.recorded_at > limit]
    if bad:
        raise InvalidTimestampError(
            "Timestamps more than 10 minutes in the future are rejected.",
            [{"field": f"points.{i}.recorded_at", "issue": "in_future"} for i in bad],
        )

    already_seen = db.scalar(
        select(IngestBatch).where(
            IngestBatch.server_id == server.id, IngestBatch.batch_id == batch.batch_id
        )
    )
    _mark_seen(server)
    if already_seen:
        db.commit()  # a retry of a batch we already stored: ignore it (idempotency)
        return 0

    db.add(IngestBatch(server_id=server.id, batch_id=batch.batch_id))
    db.add_all(
        MetricPoint(server_id=server.id, org_id=server.org_id, **p.model_dump())
        for p in batch.points
    )
    db.commit()
    return len(batch.points)
