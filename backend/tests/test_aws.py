"""AWS discovery: the free demo account, and live discovery with boto3 (stubbed, no AWS)."""

from datetime import UTC, datetime

import boto3
import pytest
from botocore.stub import Stubber

from app.modules.aws import service

KEYS = {
    "access_key_id": "AKIAABCDEFGHIJKLMNOP",
    "secret_access_key": "x" * 40,
    "regions": ["eu-west-1"],
}


def test_demo_sync_needs_no_aws_account(alice):
    client, org_id = alice
    response = client.post(f"/api/v1/orgs/{org_id}/integrations/aws/demo-sync")
    assert response.status_code == 200
    body = response.json()
    assert body["mode"] == "demo"
    assert len(body["account_id"]) == 12
    assert body["summary"]["ec2_total"] == len(body["ec2"]) > 0
    assert body["summary"]["rds_total"] == len(body["rds"]) > 0
    assert set(body["summary"]["regions"]) == {"us-east-1", "eu-west-1"}
    running = [i for i in body["ec2"] if i["state"] == "running"]
    assert all(i["cpu_utilization_percent"] is not None for i in running)


def test_demo_account_is_stable_per_org_and_different_between_orgs(alice, bob):
    a_client, a_org = alice
    b_client, b_org = bob
    url = "/api/v1/orgs/{}/integrations/aws/demo-sync"
    first = a_client.post(url.format(a_org)).json()
    again = a_client.post(url.format(a_org)).json()
    other = b_client.post(url.format(b_org)).json()
    assert [i["instance_id"] for i in first["ec2"]] == [i["instance_id"] for i in again["ec2"]]
    assert first["account_id"] != other["account_id"]


def test_linking_an_instance_marks_it_monitored(alice):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/integrations/aws/demo-sync"
    instance = next(i for i in client.post(url).json()["ec2"] if i["state"] == "running")
    assert instance["monitored"] is False
    created = client.post(
        f"/api/v1/orgs/{org_id}/servers",
        json={"name": instance["name"], "tags": ["aws", f"aws-{instance['instance_id']}"]},
    )
    assert created.status_code == 201
    again = client.post(url).json()
    linked = next(i for i in again["ec2"] if i["instance_id"] == instance["instance_id"])
    assert linked["monitored"] is True
    assert again["summary"]["ec2_monitored"] == 1


def test_bad_keys_are_rejected_before_calling_aws(alice):
    client, org_id = alice
    url = f"/api/v1/orgs/{org_id}/integrations/aws/discover"
    for bad in (
        KEYS | {"access_key_id": "not-a-key"},
        KEYS | {"secret_access_key": "short"},
        KEYS | {"regions": ["mars-north-1; rm -rf /"]},
        KEYS | {"regions": []},
    ):
        assert client.post(url, json=bad).status_code == 422


def test_viewers_cannot_use_real_keys(alice, make_client):
    client, org_id = alice
    from tests.conftest import register_and_login

    viewer = make_client()
    register_and_login(viewer, "viewer@example.com")
    client.post(
        f"/api/v1/orgs/{org_id}/members", json={"email": "viewer@example.com", "role": "viewer"}
    )
    url = f"/api/v1/orgs/{org_id}/integrations/aws"
    assert viewer.post(f"{url}/discover", json=KEYS).status_code == 403
    assert viewer.post(f"{url}/demo-sync").status_code == 200


@pytest.fixture
def stubbed_aws(monkeypatch):
    """Real boto3 clients with every AWS response stubbed: no network, no account."""
    stubs: dict[str, Stubber] = {}

    def fake_client(session, name, region):
        if name not in stubs:
            client = boto3.client(
                name, region_name=region, aws_access_key_id="AKIAEXAMPLE", aws_secret_access_key="x"
            )
            stubs[name] = Stubber(client)
            stubs[name].activate()
        return stubs[name].client

    monkeypatch.setattr(service, "_client", fake_client)
    for name in ("sts", "ec2", "rds"):
        fake_client(None, name, "eu-west-1")
    return stubs


def test_live_discovery_with_read_only_calls(alice, stubbed_aws):
    client, org_id = alice
    # Terraform tags each instance with clouddesk:server = <CloudDesk server name>.
    client.post(f"/api/v1/orgs/{org_id}/servers", json={"name": "web-1"})
    stubbed_aws["sts"].add_response(
        "get_caller_identity",
        {"Account": "123456789012", "Arn": "arn:aws:iam::123456789012:user/ro", "UserId": "AID"},
    )
    stubbed_aws["ec2"].add_response(
        "describe_instances",
        {
            "Reservations": [
                {
                    "Instances": [
                        {
                            "InstanceId": "i-0123456789abcdef0",
                            "InstanceType": "t3.micro",
                            "State": {"Name": "running", "Code": 16},
                            "Placement": {"AvailabilityZone": "eu-west-1a"},
                            "PrivateIpAddress": "10.0.0.5",
                            "LaunchTime": datetime(2026, 1, 1, tzinfo=UTC),
                            "Tags": [
                                {"Key": "Name", "Value": "web-1"},
                                {"Key": "clouddesk:server", "Value": "web-1"},
                            ],
                        }
                    ]
                }
            ]
        },
    )
    stubbed_aws["rds"].add_response(
        "describe_db_instances",
        {
            "DBInstances": [
                {
                    "DBInstanceIdentifier": "orders",
                    "Engine": "postgres",
                    "EngineVersion": "17.2",
                    "DBInstanceClass": "db.t4g.micro",
                    "DBInstanceStatus": "available",
                    "MultiAZ": False,
                    "AllocatedStorage": 20,
                    "Endpoint": {"Address": "orders.abc.eu-west-1.rds.amazonaws.com"},
                }
            ]
        },
    )
    response = client.post(f"/api/v1/orgs/{org_id}/integrations/aws/discover", json=KEYS)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["mode"] == "live"
    assert body["account_id"] == "123456789012"
    assert body["ec2"][0]["name"] == "web-1"
    assert body["ec2"][0]["monitored"] is True
    assert body["rds"][0]["engine"] == "postgres"
    assert "x" * 40 not in response.text  # the secret is never echoed


def test_rejected_keys_give_a_clear_error(alice, stubbed_aws):
    client, org_id = alice
    stubbed_aws["sts"].add_client_error(
        "get_caller_identity", service_error_code="InvalidClientTokenId", http_status_code=403
    )
    response = client.post(f"/api/v1/orgs/{org_id}/integrations/aws/discover", json=KEYS)
    assert response.status_code == 400
    assert "rejected these keys" in response.json()["error"]["message"]


def test_missing_permission_becomes_a_warning(alice, stubbed_aws):
    client, org_id = alice
    stubbed_aws["sts"].add_response(
        "get_caller_identity",
        {"Account": "123456789012", "Arn": "arn:aws:iam::123456789012:user/ro", "UserId": "AID"},
    )
    stubbed_aws["ec2"].add_response("describe_instances", {"Reservations": []})
    stubbed_aws["rds"].add_client_error(
        "describe_db_instances", service_error_code="AccessDenied", http_status_code=403
    )
    body = client.post(f"/api/v1/orgs/{org_id}/integrations/aws/discover", json=KEYS).json()
    assert body["rds"] == []
    assert body["warnings"] == ["RDS in eu-west-1: AccessDenied (check the IAM policy)"]
