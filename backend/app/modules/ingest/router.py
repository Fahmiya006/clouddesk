"""Agent endpoints: /ingest/heartbeat and /ingest/metrics (agent key auth, not cookies)."""

from fastapi import APIRouter, status

from app.modules.auth.dependencies import DbSession
from app.modules.ingest import service
from app.modules.ingest.dependencies import AgentServer
from app.modules.ingest.schemas import Accepted, Heartbeat, MetricsBatch

router = APIRouter(prefix="/ingest", tags=["ingest"])


@router.post("/heartbeat", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED)
def heartbeat(data: Heartbeat, server: AgentServer, db: DbSession) -> Accepted:
    service.record_heartbeat(db, server, data)
    return Accepted(accepted=1)


@router.post("/metrics", response_model=Accepted, status_code=status.HTTP_202_ACCEPTED)
def metrics(batch: MetricsBatch, server: AgentServer, db: DbSession) -> Accepted:
    return Accepted(accepted=service.record_metrics(db, server, batch))
