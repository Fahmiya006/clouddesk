"""Sender: sends data to the CloudDesk API over HTTPS, with retries.

How failures are handled:
  * Network error, timeout, 5xx, 408  -> retry with exponential backoff + jitter
  * 429 Too Many Requests             -> wait for the Retry-After header, then retry
  * 401 / 403                         -> AuthError: the key is wrong or revoked; retrying won't help
  * Other 4xx (400, 413, 422)         -> RejectedError: the data itself is bad; drop it
After max_retries failed attempts we raise RetryLaterError and keep the data for next cycle.
"""

from __future__ import annotations

import logging
import random
import time
from collections.abc import Callable

import httpx

from . import __version__
from .config import Config

log = logging.getLogger("clouddesk_agent.sender")

MAX_BACKOFF_SECONDS = 60.0
RETRYABLE_STATUS = {408, 429, 500, 502, 503, 504}


class SendError(Exception):
    pass


class AuthError(SendError):
    """The server refused our agent key (401/403)."""


class RejectedError(SendError):
    """The server refused the data permanently (e.g. 400/413/422)."""


class RetryLaterError(SendError):
    """All attempts failed for now; try again on a later cycle."""


def backoff_delay(attempt: int, base: float = 1.0) -> float:
    """1s, 2s, 4s, 8s ... capped at 60s, plus up to 25% random jitter.

    Jitter stops many agents that lost the network at the same time from all
    retrying at the exact same moment.
    """
    delay = min(MAX_BACKOFF_SECONDS, base * (2**attempt))
    return delay + random.uniform(0, delay * 0.25)


def _retry_after_seconds(response: httpx.Response) -> float | None:
    value = response.headers.get("Retry-After")
    try:
        return min(MAX_BACKOFF_SECONDS * 5, max(0.0, float(value))) if value else None
    except ValueError:
        return None  # HTTP-date form is rare for APIs; fall back to normal backoff


class ApiSender:
    def __init__(
        self,
        config: Config,
        transport: httpx.BaseTransport | None = None,
        sleep: Callable[[float], object] = time.sleep,
    ):
        self.config = config
        self._sleep = sleep  # injectable so tests (and shutdown) don't really wait
        self._client = httpx.Client(
            base_url=f"{config.api_url}/api/v1",
            headers={
                "Authorization": f"Bearer {config.agent_key}",
                "User-Agent": f"clouddesk-agent/{__version__}",
            },
            timeout=config.request_timeout,
            verify=config.ca_bundle or True,  # TLS certificates are always verified
            transport=transport,
            follow_redirects=False,  # never forward the key to another host
        )

    def close(self) -> None:
        self._client.close()

    def send_metrics(self, batch_id: str, points: list[dict]) -> dict:
        return self._post("/ingest/metrics", {"batch_id": batch_id, "points": points})

    def send_heartbeat(self, info: dict) -> dict:
        return self._post("/ingest/heartbeat", info)

    def _post(self, path: str, body: dict) -> dict:
        last_problem = "unknown"
        for attempt in range(self.config.max_retries):
            wait: float | None = None
            try:
                response = self._client.post(path, json=body)
            except httpx.TransportError as exc:  # DNS failure, refused, timeout, TLS error
                last_problem = f"{type(exc).__name__}: {exc}"
            else:
                status = response.status_code
                if 200 <= status < 300:
                    return _json_or_empty(response)
                if status in (401, 403):
                    raise AuthError(f"API refused the agent key (HTTP {status})")
                if status not in RETRYABLE_STATUS:
                    detail = _error_text(response)
                    raise RejectedError(f"API rejected the data (HTTP {status}): {detail}")
                last_problem = f"HTTP {status}"
                if status == 429:
                    wait = _retry_after_seconds(response)

            if attempt + 1 < self.config.max_retries:
                wait = backoff_delay(attempt) if wait is None else wait
                log.warning(
                    "send failed, will retry",
                    extra={"fields": {"path": path, "attempt": attempt + 1,
                                      "problem": last_problem, "retry_in_s": round(wait, 1)}},
                )
                self._sleep(wait)
        raise RetryLaterError(
            f"{path} failed after {self.config.max_retries} attempts: {last_problem}"
        )


def _json_or_empty(response: httpx.Response) -> dict:
    try:
        data = response.json()
        return data if isinstance(data, dict) else {}
    except ValueError:
        return {}


def _error_text(response: httpx.Response) -> str:
    try:
        return str(response.json().get("error", {}).get("message", ""))[:200]
    except (ValueError, AttributeError):
        return response.text[:200]
