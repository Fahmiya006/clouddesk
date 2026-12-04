"""Shape of the noise reduction report."""

from datetime import datetime

from pydantic import BaseModel, Field


class NoisyService(BaseModel):
    name: str
    kind: str  # server | application
    alerts: int
    share_percent: float
    flapping_alerts: int  # recovered within 5 minutes
    incidents: int


class NoiseReport(BaseModel):
    from_: datetime = Field(alias="from")
    to: datetime
    raw_alerts: int  # every alert that fired in the period (all severities)
    alerts_in_incidents: int  # alerts that opened or joined an incident from this period
    incidents: int
    compression_ratio: float | None  # alerts_in_incidents / incidents
    noise_reduction_percent: float | None  # share of those alerts that did NOT become incidents
    alert_groups: int  # all alerts clustered by time + relatedness
    group_compression_ratio: float | None  # raw_alerts / alert_groups
    resolved_incidents: int
    mean_time_to_resolve_seconds: float | None
    top_noisy_services: list[NoisyService]

    model_config = {"populate_by_name": True}
