"""Shapes for AWS discovery."""

import re
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, Field, SecretStr

_REGION = re.compile(r"^[a-z]{2}(-gov|-iso[a-z]?)?-[a-z]+-\d$")


def _region(value: str) -> str:
    if not _REGION.fullmatch(value):
        raise ValueError("Not an AWS region name (e.g. us-east-1).")
    return value


Region = Annotated[str, AfterValidator(_region)]


class AwsCredentials(BaseModel):
    """Read-only IAM user keys. Used for this one request, never stored or logged."""

    access_key_id: Annotated[str, Field(pattern=r"^(AKIA|ASIA)[A-Z0-9]{16}$")]
    secret_access_key: SecretStr = Field(min_length=40, max_length=40)
    session_token: SecretStr | None = Field(default=None, max_length=2048)
    regions: list[Region] = Field(default=["us-east-1"], min_length=1, max_length=5)
    include_cloudwatch: bool = Field(
        default=False,
        description="Also read average CPUUtilization from CloudWatch (GetMetricData is a "
        "paid API beyond AWS's free tier, so it's off by default).",
    )


class Ec2Instance(BaseModel):
    instance_id: str
    name: str | None
    instance_type: str
    state: str
    region: str
    availability_zone: str | None
    private_ip: str | None
    public_ip: str | None
    platform: str
    launch_time: datetime | None
    tags: dict[str, str]
    cpu_utilization_percent: float | None  # CloudWatch average, last hour
    monitored: bool  # a CloudDesk server is already linked to this instance


class RdsInstance(BaseModel):
    db_instance_id: str
    engine: str
    engine_version: str
    instance_class: str
    status: str
    region: str
    multi_az: bool
    storage_gb: int
    endpoint: str | None


class DiscoverySummary(BaseModel):
    ec2_total: int
    ec2_running: int
    ec2_monitored: int
    rds_total: int
    regions: list[str]


class DiscoveryResult(BaseModel):
    mode: Literal["demo", "live"]
    account_id: str
    account_alias: str | None
    synced_at: datetime
    summary: DiscoverySummary
    ec2: list[Ec2Instance]
    rds: list[RdsInstance]
    warnings: list[str] = []
