"""Shapes the agent sends. Contract agreed with the agent: API_DESIGN.md section 2.7."""

from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

Percent = Annotated[float, Field(ge=0, le=100)]
BytesPerSec = Annotated[int, Field(ge=0)]


class MetricPointIn(BaseModel):
    recorded_at: AwareDatetime  # must include a time zone, e.g. "...Z"
    cpu_percent: Percent | None = None
    memory_percent: Percent | None = None
    disk_percent: Percent | None = None
    load_1m: Annotated[float, Field(ge=0)] | None = None
    net_in_bytes_per_sec: BytesPerSec | None = None
    net_out_bytes_per_sec: BytesPerSec | None = None


class MetricsBatch(BaseModel):
    batch_id: Annotated[str, Field(min_length=1, max_length=100)]
    points: Annotated[list[MetricPointIn], Field(min_length=1, max_length=100)]


class Heartbeat(BaseModel):
    # Extra fields (uptime_seconds, os_details) are accepted and ignored for now.
    model_config = ConfigDict(extra="ignore")

    hostname: Annotated[str, Field(min_length=1, max_length=255)]
    os: Annotated[str, Field(max_length=255)] | None = None
    agent_version: Annotated[str, Field(max_length=50)] | None = None


class Accepted(BaseModel):
    accepted: int
