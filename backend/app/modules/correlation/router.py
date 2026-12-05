"""GET /orgs/{org_id}/reports/noise: alert compression, noisy services, time to resolve."""

from datetime import timedelta

from fastapi import APIRouter

from app.core.cache import cached
from app.core.config import get_settings
from app.core.models import utcnow
from app.modules.analytics.router import From, To
from app.modules.analytics.service import resolve_period
from app.modules.auth.dependencies import DbSession
from app.modules.correlation import service
from app.modules.correlation.schemas import NoiseReport
from app.modules.orgs.dependencies import ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/reports", tags=["analytics"])
DEFAULT_PERIOD = timedelta(days=30)


@router.get("/noise", response_model=NoiseReport)
def noise(access: ViewerAccess, db: DbSession, start: From = None, end: To = None):
    """How much alert noise was grouped away, the noisiest services, and mean time to resolve.

    Defaults to the last 30 days; at most 90 days.
    """
    sent = {"from": start, "to": end}  # cache key: the times as sent
    end = end or utcnow()
    start, end = resolve_period(start or end - DEFAULT_PERIOD, end)
    return cached(
        access.org_id,
        "report_noise",
        sent,
        NoiseReport,
        lambda: service.noise_report(db, access.org_id, start, end),
        get_settings().analytics_cache_ttl_seconds,
    )
