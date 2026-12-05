"""Agent endpoints: /ingest/heartbeat and /ingest/metrics (agent key auth, not cookies)."""

from fastapi import APIRouter, status

from app.core import live
from app.core.cache import invalidate_org
from app.modules.auth.dependencies import DbSession
from app.modules.ingest import service
from app.modules.ingest.dependencies import AgentServer
from app.modules.ingest.schemas import Accepted, Heartbeat, MetricsBatch

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/heartbeat", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED)
def heartbeat(data: Heartbeat, server: AgentServer, db: DbSession) -> Accepted:
    was = server.status
    service.record_heartbeat(db, server, data)
    invalidate_org(server.org_id)  # server status may have changed
    if was != server.status:
        live.publish(server.org_id, "server_status", _server_fields(server))
    return Accepted(accepted=1)


@router.post("/metrics", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED)
def metrics(batch: MetricsBatch, server: AgentServer, db: DbSession) -> Accepted:
    accepted = service.record_metrics(db, server, batch)
    invalidate_org(server.org_id)  # new metrics: cached dashboards are out of date
    if accepted:
        # Only this server's org gets the event (the server comes from the agent key).
        latest = max(batch.points, key=lambda p: p.recorded_at)
        live.publish(
            server.org_id,
            "metrics",
            _server_fields(server) | {"point": latest.model_dump(mode="json")},
        )
    return Accepted(accepted=accepted)


def _server_fields(server) -> dict:
    return {"server_id": server.id, "server_name": server.name, "status": server.status}
