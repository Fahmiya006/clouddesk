"""Predictive insights: CPU/memory spikes and disk-full forecasts for an organisation."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.modules.auth.dependencies import DbSession
from app.modules.insights import service
from app.modules.insights.anomaly import Method
from app.modules.insights.schemas import PredictiveInsights
from app.modules.orgs.dependencies import ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/insights", tags=["insights"])


@router.get("/predictive", response_model=PredictiveInsights)
def predictive(
    access: ViewerAccess,
    db: DbSession,
    method: Annotated[Method, Query(description="zscore or isolation_forest")] = "zscore",
):
    """Unusual CPU/memory spikes (last 24 h) and when each disk will reach 95% (last 7 days)."""
    return service.predictive_insights(db, access.org_id, method)
