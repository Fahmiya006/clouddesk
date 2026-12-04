"""POST /orgs/{org_id}/incidents/{incident_id}/diagnose: plain-English root cause + fix."""

import uuid

from fastapi import APIRouter

from app.core.rate_limit import enforce_rate_limit
from app.modules.auth.dependencies import DbSession
from app.modules.diagnosis import service
from app.modules.diagnosis.schemas import Diagnosis
from app.modules.orgs.dependencies import ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/incidents", tags=["incidents"])

# Free AI tiers have small quotas: at most 20 diagnoses per organisation per 10 minutes.
LIMIT, WINDOW_SECONDS = 20, 600


@router.post("/{incident_id}/diagnose", response_model=Diagnosis)
def diagnose(incident_id: uuid.UUID, access: ViewerAccess, db: DbSession):
    """Analyse the incident's alerts, metrics and recent logs and suggest a cause and fix.

    Uses Gemini or Groq when a key is configured, otherwise a built-in rule-based analyzer.
    Nothing is saved; secrets, emails and IPs are removed before anything is sent out.
    """
    enforce_rate_limit(f"rl:diagnose:{access.org_id}", LIMIT, WINDOW_SECONDS)
    return service.diagnose(db, access.org_id, incident_id)
