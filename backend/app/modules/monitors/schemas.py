"""Shapes for monitors (registered websites / APIs)."""

import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import (
    AfterValidator,
    BaseModel,
    Field,
    StringConstraints,
    field_serializer,
)

from app.core.schemas import ORMModel
from app.modules.monitors.url_safety import validate_monitor_url

MonitorName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
# Syntax-only check here; the service also checks DNS (see url_safety.py).
SafeUrl = Annotated[str, AfterValidator(lambda url: validate_monitor_url(url, resolve=False))]
Interval = Literal[60, 300, 600, 1800]
Timeout = Annotated[int, Field(ge=1, le=30)]
StatusCodes = Annotated[list[Annotated[int, Field(ge=100, le=599)]], Field(max_length=10)]
HEADER_NAME = re.compile(r"^[!#$%&'*+.^_`|~0-9A-Za-z-]{1,100}$")  # the HTTP "token" rule
FORBIDDEN_HEADERS = {"host", "content-length", "transfer-encoding", "connection"}
MASK = "********"


def _check_headers(headers: dict[str, str]) -> dict[str, str]:
    for name, value in headers.items():
        if not HEADER_NAME.match(name):
            raise ValueError(f"Invalid header name: {name!r}.")
        if name.lower() in FORBIDDEN_HEADERS:
            raise ValueError(f"The {name} header can't be set.")
        if "\r" in value or "\n" in value:
            raise ValueError("Header values can't contain line breaks.")
    return headers


Headers = Annotated[
    dict[str, Annotated[str, Field(max_length=1000)]],
    Field(max_length=20),
    AfterValidator(_check_headers),
]


class MonitorCreate(BaseModel):
    name: MonitorName
    type: Literal["http"] = "http"
    url: SafeUrl
    method: Literal["GET", "HEAD"] = "GET"
    interval_seconds: Interval = 300
    timeout_seconds: Timeout = 10
    expected_status_codes: StatusCodes = []
    request_headers: Headers | None = None


class MonitorUpdate(BaseModel):
    """PATCH: send only the fields you want to change."""

    name: MonitorName | None = None
    url: SafeUrl | None = None
    method: Literal["GET", "HEAD"] | None = None
    interval_seconds: Interval | None = None
    timeout_seconds: Timeout | None = None
    expected_status_codes: StatusCodes | None = None
    request_headers: Headers | None = None


class MonitorOut(ORMModel):
    id: uuid.UUID
    name: str
    type: str
    url: str
    method: str
    interval_seconds: int
    timeout_seconds: int
    expected_status_codes: list[int]
    request_headers: dict[str, str] | None
    is_active: bool
    current_status: str
    last_checked_at: datetime | None
    next_check_at: datetime
    created_at: datetime
    updated_at: datetime

    @field_serializer("request_headers")
    def mask_header_values(self, headers: dict[str, str] | None):
        """Header values often hold secrets (API tokens), so they are never sent back.
        To change them, send the new headers in a PATCH."""
        return {name: MASK for name in headers} if headers else headers


class UptimeOut(BaseModel):
    """Percentages of successful checks. null = no checks in that period yet."""

    uptime_24h: float | None
    uptime_7d: float | None
    uptime_30d: float | None


class CheckResultOut(ORMModel):
    id: int
    checked_at: datetime
    is_up: bool
    status_code: int | None
    response_time_ms: int | None
    error: str | None


class CheckResultPage(BaseModel):
    items: list[CheckResultOut]
    next_cursor: str | None
    has_more: bool


class ResponseTimePoint(BaseModel):
    t: datetime
    avg_response_ms: float | None
    checks: int
    failures: int


class ResponseTimeSeries(BaseModel):
    range: str
    bucket_seconds: int
    points: list[ResponseTimePoint]
