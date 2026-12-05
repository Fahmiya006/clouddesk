"""AWS integration endpoints: /orgs/{org_id}/integrations/aws/...

- POST .../demo-sync   a built-in sample account: try discovery with no AWS account at all.
- POST .../discover    your own account, with READ-ONLY IAM keys (used once, never stored).
"""

from fastapi import APIRouter
from starlette.concurrency import run_in_threadpool

from app.core.rate_limit import enforce_rate_limit
from app.modules.auth.dependencies import DbSession
from app.modules.aws import service
from app.modules.aws.schemas import AwsCredentials, DiscoveryResult
from app.modules.orgs.dependencies import MemberAccess, ViewerAccess

router = APIRouter(prefix="/orgs/{org_id}/integrations/aws", tags=["aws"])


@router.post("/demo-sync", response_model=DiscoveryResult)
def demo_sync(access: ViewerAccess, db: DbSession) -> DiscoveryResult:
    enforce_rate_limit(f"rl:aws-demo:{access.org_id}", limit=30, window_seconds=60)
    return service.demo_discovery(db, access.org_id)


@router.post("/discover", response_model=DiscoveryResult)
async def discover(data: AwsCredentials, access: MemberAccess, db: DbSession) -> DiscoveryResult:
    # Each discovery makes several AWS calls; keep it gentle.
    await run_in_threadpool(enforce_rate_limit, f"rl:aws:{access.org_id}", 6, 60)
    return await run_in_threadpool(service.live_discovery, db, access.org_id, data)
