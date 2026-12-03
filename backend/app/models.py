"""Imports every model so SQLAlchemy and Alembic know about all tables.

When you add a models.py to a new module, import it here too.
"""

from app.modules.api_keys.models import ApiKey
from app.modules.auth.models import RefreshToken
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.orgs.models import Membership, Organization
from app.modules.servers.models import IngestBatch, MetricPoint, Server
from app.modules.users.models import User

__all__ = [
    "ApiKey",
    "CheckResult",
    "IngestBatch",
    "Membership",
    "MetricPoint",
    "Monitor",
    "Organization",
    "RefreshToken",
    "Server",
    "User",
]
