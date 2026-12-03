"""Imports every model so SQLAlchemy and Alembic know about all tables.

When you add a models.py to a new module, import it here too.
"""

from app.modules.alerts.models import Alert, AlertRule
from app.modules.api_keys.models import ApiKey
from app.modules.audit.models import AuditLog
from app.modules.auth.models import RefreshToken
from app.modules.incidents.models import Incident, IncidentEvent
from app.modules.logs.models import LogRecord
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.orgs.models import Membership, Organization
from app.modules.servers.models import IngestBatch, MetricPoint, Server
from app.modules.users.models import User

__all__ = [
    "Alert",
    "AlertRule",
    "AuditLog",
    "Incident",
    "IncidentEvent",
    "ApiKey",
    "CheckResult",
    "IngestBatch",
    "LogRecord",
    "Membership",
    "MetricPoint",
    "Monitor",
    "Organization",
    "RefreshToken",
    "Server",
    "User",
]
