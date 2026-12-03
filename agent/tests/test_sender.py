"""Sender tests use httpx.MockTransport: a fake network that answers from a Python function."""

import httpx
import pytest

from clouddesk_agent.sender import (
    ApiSender,
    AuthError,
    RejectedError,
    RetryLaterError,
    backoff_delay,
)


def make_sender(make_config, responses, sleeps=None):
    """responses: list of httpx.Response or Exception, returned in order."""
    seen = []

    def handler(request):
        seen.append(request)
        item = responses.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    sleeps = [] if sleeps is None else sleeps
    sender = ApiSender(make_config(), transport=httpx.MockTransport(handler), sleep=sleeps.append)
    return sender, seen


def test_sends_bearer_key_and_payload(make_config):
    sender, seen = make_sender(make_config, [httpx.Response(202, json={"accepted": 1})])
    assert sender.send_metrics("b-1", [{"cpu_percent": 1.0}]) == {"accepted": 1}
    req = seen[0]
    assert str(req.url) == "https://api.example.test/api/v1/ingest/metrics"
    assert req.headers["Authorization"] == "Bearer cd_agent_test"
    assert b'"batch_id":"b-1"' in req.content.replace(b" ", b"")


def test_retries_network_errors_then_succeeds(make_config):
    sleeps = []
    sender, seen = make_sender(make_config, [
        httpx.ConnectError("refused"), httpx.Response(503),
        httpx.Response(202, json={"accepted": 1}),
    ], sleeps)
    sender.send_heartbeat({"hostname": "h"})
    assert len(seen) == 3
    assert len(sleeps) == 2 and sleeps[0] < sleeps[1]  # backoff grows


def test_honours_retry_after_on_429(make_config):
    sleeps = []
    sender, _ = make_sender(make_config, [
        httpx.Response(429, headers={"Retry-After": "7"}), httpx.Response(202, json={}),
    ], sleeps)
    sender.send_metrics("b", [{}])
    assert sleeps == [7.0]


def test_gives_up_after_max_retries(make_config):
    sender, seen = make_sender(make_config, [httpx.ReadTimeout("slow")] * 3)
    with pytest.raises(RetryLaterError):
        sender.send_metrics("b", [{}])
    assert len(seen) == 3  # max_retries=3 in the test config


@pytest.mark.parametrize("status", [401, 403])
def test_auth_failure_is_not_retried(make_config, status):
    sender, seen = make_sender(make_config, [httpx.Response(status)])
    with pytest.raises(AuthError):
        sender.send_metrics("b", [{}])
    assert len(seen) == 1


def test_validation_error_is_not_retried(make_config):
    body = {"error": {"code": "validation_error", "message": "bad point"}}
    sender, seen = make_sender(make_config, [httpx.Response(422, json=body)])
    with pytest.raises(RejectedError, match="bad point"):
        sender.send_metrics("b", [{}])
    assert len(seen) == 1


def test_backoff_is_capped():
    assert backoff_delay(0) >= 1
    assert backoff_delay(20) <= 60 * 1.25
