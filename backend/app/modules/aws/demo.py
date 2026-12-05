"""A built-in, fictional AWS account so anyone can try discovery without an AWS account.

Nothing here calls AWS. The data is generated from the organisation's ID, so each org
sees a stable "account" (same instances on every sync) while CPU numbers move a little
between syncs, like real CloudWatch data would.
"""

import hashlib
import random
import uuid
from datetime import timedelta

from app.core.models import utcnow

_FLEET = [
    # name, type, state, region, az suffix, platform, tags
    (
        "web-prod-1",
        "t3.micro",
        "running",
        "us-east-1",
        "a",
        "Linux/UNIX",
        {"env": "production", "role": "web"},
    ),
    (
        "web-prod-2",
        "t3.micro",
        "running",
        "us-east-1",
        "b",
        "Linux/UNIX",
        {"env": "production", "role": "web"},
    ),
    (
        "api-prod-1",
        "t3.small",
        "running",
        "us-east-1",
        "a",
        "Linux/UNIX",
        {"env": "production", "role": "api"},
    ),
    (
        "worker-prod-1",
        "t3.small",
        "running",
        "us-east-1",
        "c",
        "Linux/UNIX",
        {"env": "production", "role": "worker"},
    ),
    (
        "bastion",
        "t3.nano",
        "stopped",
        "us-east-1",
        "a",
        "Linux/UNIX",
        {"env": "shared", "role": "bastion"},
    ),
    (
        "web-eu-1",
        "t3.micro",
        "running",
        "eu-west-1",
        "a",
        "Linux/UNIX",
        {"env": "production", "role": "web"},
    ),
    (
        "staging-all-in-one",
        "t3.micro",
        "running",
        "eu-west-1",
        "b",
        "Linux/UNIX",
        {"env": "staging"},
    ),
    ("reporting-win", "t3.medium", "stopped", "eu-west-1", "a", "Windows", {"env": "internal"}),
]
_DATABASES = [
    ("orders-db", "postgres", "17.2", "db.t4g.micro", "available", "us-east-1", True, 20),
    ("analytics-db", "mysql", "8.4.3", "db.t4g.micro", "available", "us-east-1", False, 50),
    ("staging-db", "postgres", "16.6", "db.t4g.micro", "stopped", "eu-west-1", False, 20),
]


def _seeded(org_id: uuid.UUID, salt: str) -> random.Random:
    digest = hashlib.sha256(f"{org_id}:{salt}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def demo_account(org_id: uuid.UUID) -> dict:
    """The raw discovery for this org's demo account (monitored flags added by the service)."""
    rng = _seeded(org_id, "fleet")
    jitter = random.Random()  # CPU moves between syncs
    account_id = "".join(str(rng.randint(0, 9)) for _ in range(12))
    now = utcnow()
    ec2 = []
    for i, (name, itype, state, region, az, platform, tags) in enumerate(_FLEET):
        running = state == "running"
        base_cpu = rng.uniform(4, 70)
        ec2.append(
            {
                "instance_id": "i-" + hashlib.sha256(f"{org_id}:{name}".encode()).hexdigest()[:17],
                "name": name,
                "instance_type": itype,
                "state": state,
                "region": region,
                "availability_zone": f"{region}{az}",
                "private_ip": f"10.{rng.randint(0, 3)}.{rng.randint(0, 255)}.{10 + i}",
                "public_ip": f"203.0.113.{20 + i}"
                if running and tags.get("role") == "web"
                else None,
                "platform": platform,
                "launch_time": now - timedelta(days=rng.randint(3, 400), hours=rng.randint(0, 23)),
                "tags": {"Name": name, **tags, "managed-by": "terraform"},
                "cpu_utilization_percent": (
                    round(min(99.0, max(0.5, base_cpu + jitter.uniform(-6, 6))), 1)
                    if running
                    else None
                ),
            }
        )
    rds = [
        {
            "db_instance_id": name,
            "engine": engine,
            "engine_version": version,
            "instance_class": cls,
            "status": status,
            "region": region,
            "multi_az": multi_az,
            "storage_gb": storage,
            "endpoint": (
                f"{name}.c{account_id[:6]}.{region}.rds.amazonaws.com"
                if status == "available"
                else None
            ),
        }
        for name, engine, version, cls, status, region, multi_az, storage in _DATABASES
    ]
    return {
        "mode": "demo",
        "account_id": account_id,
        "account_alias": "clouddesk-demo",
        "ec2": ec2,
        "rds": rds,
        "warnings": [],
    }
