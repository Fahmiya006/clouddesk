"""Discovery: list EC2 instances and RDS databases, then mark which ones CloudDesk monitors.

Live mode uses boto3 with READ-ONLY calls only (sts:GetCallerIdentity,
ec2:DescribeInstances, rds:DescribeDBInstances, optionally cloudwatch:GetMetricData).
The keys live only in memory for the duration of the request: they are never stored,
logged, cached or returned.
"""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, ServiceUnavailableError
from app.core.models import utcnow
from app.modules.aws.demo import demo_account
from app.modules.aws.schemas import AwsCredentials, DiscoveryResult
from app.modules.servers.models import Server

logger = logging.getLogger(__name__)

MAX_INSTANCES_PER_REGION = 500
AWS_TAG_PREFIX = "aws-"  # servers linked to an instance carry the tag "aws-i-0abc..."


class AwsDiscoveryError(AppError):
    status_code = 400
    code = "aws_error"


EC2_SERVER_TAG = "clouddesk:server"  # set by infra/terraform on every instance it creates


def _org_servers(db: Session, org_id: uuid.UUID) -> tuple[set[str], set[str]]:
    """(instance IDs linked by an "aws-<instance id>" tag, server names) for this org only."""
    rows = db.execute(select(Server.name, Server.tags).where(Server.org_id == org_id)).all()
    linked = {
        tag[len(AWS_TAG_PREFIX) :]
        for _, tags in rows
        for tag in tags or []
        if tag.startswith(AWS_TAG_PREFIX)
    }
    return linked, {name for name, _ in rows}


def _finish(db: Session, org_id: uuid.UUID, raw: dict) -> DiscoveryResult:
    linked, names = _org_servers(db, org_id)
    for instance in raw["ec2"]:
        # Linked by hand ("aws-i-..." tag in CloudDesk) or created by our Terraform module
        # (EC2 tag clouddesk:server = the CloudDesk server name).
        instance["monitored"] = (
            instance["instance_id"] in linked or instance["tags"].get(EC2_SERVER_TAG) in names
        )
    ec2, rds = raw["ec2"], raw["rds"]
    raw["synced_at"] = utcnow()
    raw["summary"] = {
        "ec2_total": len(ec2),
        "ec2_running": sum(1 for i in ec2 if i["state"] == "running"),
        "ec2_monitored": sum(1 for i in ec2 if i["monitored"]),
        "rds_total": len(rds),
        "regions": sorted({i["region"] for i in ec2} | {d["region"] for d in rds}),
    }
    return DiscoveryResult.model_validate(raw)


def demo_discovery(db: Session, org_id: uuid.UUID) -> DiscoveryResult:
    return _finish(db, org_id, demo_account(org_id))


# --- Live (boto3) ---------------------------------------------------------------------


def _boto3():
    try:
        import boto3  # imported lazily: only needed when someone connects a real account
        from botocore.config import Config
    except ImportError as exc:  # pragma: no cover
        raise ServiceUnavailableError("boto3 is not installed on this server.") from exc
    return boto3, Config


def make_session(creds: AwsCredentials):
    boto3, _ = _boto3()
    return boto3.session.Session(
        aws_access_key_id=creds.access_key_id,
        aws_secret_access_key=creds.secret_access_key.get_secret_value(),
        aws_session_token=creds.session_token.get_secret_value() if creds.session_token else None,
    )


def _client(session, service: str, region: str):
    _, Config = _boto3()
    config = Config(
        region_name=region,
        connect_timeout=5,
        read_timeout=10,
        retries={"max_attempts": 2, "mode": "standard"},
    )
    return session.client(service, config=config)


def _tag_dict(tags: list[dict] | None) -> dict[str, str]:
    return {t["Key"]: t["Value"] for t in (tags or []) if "Key" in t}


def _ec2_in_region(session, region: str) -> list[dict]:
    client = _client(session, "ec2", region)
    found: list[dict] = []
    paginator = client.get_paginator("describe_instances")
    for page in paginator.paginate(PaginationConfig={"MaxItems": MAX_INSTANCES_PER_REGION}):
        for reservation in page.get("Reservations", []):
            for inst in reservation.get("Instances", []):
                tags = _tag_dict(inst.get("Tags"))
                found.append(
                    {
                        "instance_id": inst["InstanceId"],
                        "name": tags.get("Name"),
                        "instance_type": inst.get("InstanceType", "unknown"),
                        "state": inst.get("State", {}).get("Name", "unknown"),
                        "region": region,
                        "availability_zone": inst.get("Placement", {}).get("AvailabilityZone"),
                        "private_ip": inst.get("PrivateIpAddress"),
                        "public_ip": inst.get("PublicIpAddress"),
                        "platform": inst.get("PlatformDetails", "Linux/UNIX"),
                        "launch_time": inst.get("LaunchTime"),
                        "tags": tags,
                        "cpu_utilization_percent": None,
                    }
                )
    return found


def _rds_in_region(session, region: str) -> list[dict]:
    client = _client(session, "rds", region)
    out = []
    for page in client.get_paginator("describe_db_instances").paginate():
        for db in page.get("DBInstances", []):
            out.append(
                {
                    "db_instance_id": db["DBInstanceIdentifier"],
                    "engine": db.get("Engine", "unknown"),
                    "engine_version": db.get("EngineVersion", ""),
                    "instance_class": db.get("DBInstanceClass", ""),
                    "status": db.get("DBInstanceStatus", "unknown"),
                    "region": region,
                    "multi_az": bool(db.get("MultiAZ")),
                    "storage_gb": int(db.get("AllocatedStorage") or 0),
                    "endpoint": (db.get("Endpoint") or {}).get("Address"),
                }
            )
    return out


def _cloudwatch_cpu(session, region: str, instances: list[dict]) -> None:
    running = [i for i in instances if i["state"] == "running"][:100]  # GetMetricData max 500
    if not running:
        return
    client = _client(session, "cloudwatch", region)
    now = utcnow()
    queries = [
        {
            "Id": f"cpu{n}",
            "MetricStat": {
                "Metric": {
                    "Namespace": "AWS/EC2",
                    "MetricName": "CPUUtilization",
                    "Dimensions": [{"Name": "InstanceId", "Value": inst["instance_id"]}],
                },
                "Period": 3600,
                "Stat": "Average",
            },
        }
        for n, inst in enumerate(running)
    ]
    result = client.get_metric_data(
        MetricDataQueries=queries, StartTime=now - timedelta(hours=1), EndTime=now
    )
    by_id = {r["Id"]: r.get("Values") or [] for r in result.get("MetricDataResults", [])}
    for n, inst in enumerate(running):
        values = by_id.get(f"cpu{n}")
        if values:
            inst["cpu_utilization_percent"] = round(float(values[0]), 1)


def live_discovery(db: Session, org_id: uuid.UUID, creds: AwsCredentials) -> DiscoveryResult:
    from botocore.exceptions import BotoCoreError, ClientError

    session = make_session(creds)
    try:
        identity = _client(session, "sts", creds.regions[0]).get_caller_identity()
    except ClientError as exc:
        code = exc.response.get("Error", {}).get("Code", "")
        raise AwsDiscoveryError(
            "AWS rejected these keys. Check the access key ID and secret."
            if code in {"InvalidClientTokenId", "SignatureDoesNotMatch", "ExpiredToken"}
            else f"AWS refused the request ({code or 'unknown error'})."
        ) from None
    except BotoCoreError:
        raise AwsDiscoveryError("Could not reach AWS. Try again in a moment.") from None

    raw: dict = {
        "mode": "live",
        "account_id": identity["Account"],
        "account_alias": None,
        "ec2": [],
        "rds": [],
        "warnings": [],
    }
    for region in creds.regions:
        for label, fn in (("EC2", _ec2_in_region), ("RDS", _rds_in_region)):
            try:
                rows = fn(session, region)
            except ClientError as exc:
                code = exc.response.get("Error", {}).get("Code", "error")
                raw["warnings"].append(f"{label} in {region}: {code} (check the IAM policy)")
                continue
            except BotoCoreError:
                raw["warnings"].append(f"{label} in {region}: could not reach AWS")
                continue
            raw["ec2" if label == "EC2" else "rds"].extend(rows)
        if creds.include_cloudwatch:
            try:
                _cloudwatch_cpu(session, region, [i for i in raw["ec2"] if i["region"] == region])
            except (ClientError, BotoCoreError):
                raw["warnings"].append(f"CloudWatch in {region}: no access (CPU not shown)")
    logger.info(
        "AWS discovery for org %s: %d EC2, %d RDS", org_id, len(raw["ec2"]), len(raw["rds"])
    )
    return _finish(db, org_id, raw)
