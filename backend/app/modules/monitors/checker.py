"""The uptime checker: performs one HTTP check and updates the monitor.

Safety (SSRF): before EVERY request, including each redirect, we resolve the
host name and refuse if any address is private, loopback or reserved. A
public-looking name like "evil.example" can point at 127.0.0.1, so checking
the URL text alone (as we do on save) is not enough.

Status rule: one success = "up"; two failures in a row = "down".
"""

import ipaddress
import logging
import socket
import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass
from datetime import timedelta
from urllib.parse import urljoin, urlsplit

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import utcnow
from app.modules.monitors.models import CheckResult, Monitor
from app.modules.monitors.url_safety import validate_monitor_url

logger = logging.getLogger(__name__)

FAILURES_BEFORE_DOWN = 2
MAX_REDIRECTS = 3
USER_AGENT = "CloudDeskBot/0.1 (+uptime check)"

Resolver = Callable[[str, int], list[str]]


class UnsafeDestinationError(Exception):
    pass


class DnsLookupError(Exception):
    pass


@dataclass
class CheckOutcome:
    is_up: bool
    status_code: int | None = None
    response_time_ms: int | None = None
    error: str | None = None


def resolve_host(host: str, port: int) -> list[str]:
    """All IP addresses a host name points to (IPv4 and IPv6)."""
    infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def assert_public_destination(url: str, resolver: Resolver) -> None:
    try:
        validate_monitor_url(url)
    except ValueError as exc:
        raise UnsafeDestinationError(str(exc)) from exc
    parts = urlsplit(url)
    port = parts.port or (443 if parts.scheme == "https" else 80)
    try:
        addresses = resolver(parts.hostname or "", port)
    except OSError as exc:
        raise DnsLookupError() from exc
    if not addresses:
        raise DnsLookupError()
    for address in addresses:
        if not ipaddress.ip_address(address.split("%")[0]).is_global:
            raise UnsafeDestinationError("Host resolves to a private or reserved address")


def is_expected_status(monitor: Monitor, status_code: int) -> bool:
    if monitor.expected_status_codes:
        return status_code in monitor.expected_status_codes
    return 200 <= status_code < 300


def perform_check(
    monitor: Monitor, client: httpx.Client, resolver: Resolver = resolve_host
) -> CheckOutcome:
    """Make the HTTP request(s) and decide up/down. Never raises for network problems."""
    url = monitor.url
    headers = {"User-Agent": USER_AGENT, **(monitor.request_headers or {})}
    start = time.perf_counter()
    try:
        for hop in range(MAX_REDIRECTS + 1):
            assert_public_destination(url, resolver)
            request = client.build_request(
                monitor.method, url, headers=headers, timeout=monitor.timeout_seconds
            )
            # stream=True: we only need the status, not the (possibly huge) body.
            response = client.send(request, stream=True, follow_redirects=False)
            response.close()
            location = response.headers.get("location")
            if response.is_redirect and location and hop < MAX_REDIRECTS:
                url = urljoin(url, location)  # follow it ourselves, re-checking safety
                continue
            break
    except UnsafeDestinationError as exc:
        return CheckOutcome(is_up=False, error=f"blocked: {exc}")
    except DnsLookupError:
        return CheckOutcome(is_up=False, error="dns lookup failed")
    except httpx.TimeoutException:
        return CheckOutcome(is_up=False, error="timeout", response_time_ms=_ms_since(start))
    except httpx.ConnectError:
        return CheckOutcome(is_up=False, error="connection failed")
    except httpx.HTTPError as exc:
        return CheckOutcome(is_up=False, error=f"request failed: {type(exc).__name__}")

    elapsed = _ms_since(start)
    up = is_expected_status(monitor, response.status_code)
    return CheckOutcome(
        is_up=up,
        status_code=response.status_code,
        response_time_ms=elapsed,
        error=None if up else f"unexpected status {response.status_code}",
    )


def _ms_since(start: float) -> int:
    return int((time.perf_counter() - start) * 1000)


def apply_outcome(db: Session, monitor: Monitor, outcome: CheckOutcome) -> tuple[str, str]:
    """Save the result and update the monitor's status. Returns (old_status, new_status)."""
    now = utcnow()
    db.add(
        CheckResult(
            monitor_id=monitor.id,
            checked_at=now,
            is_up=outcome.is_up,
            status_code=outcome.status_code,
            response_time_ms=outcome.response_time_ms,
            error=outcome.error,
        )
    )
    old_status = monitor.current_status
    if outcome.is_up:
        monitor.consecutive_failures = 0
        monitor.current_status = "up"
    else:
        monitor.consecutive_failures += 1
        if monitor.consecutive_failures >= FAILURES_BEFORE_DOWN:
            monitor.current_status = "down"
    monitor.last_checked_at = now
    monitor.next_check_at = now + timedelta(seconds=monitor.interval_seconds)
    db.commit()
    return old_status, monitor.current_status


def claim_due_monitors(db: Session, limit: int = 500) -> list[uuid.UUID]:
    """Find active monitors whose check is due, and push their next check into the future
    so the next dispatcher run doesn't queue them twice."""
    now = utcnow()
    monitors = db.scalars(
        select(Monitor)
        .where(Monitor.is_active.is_(True), Monitor.next_check_at <= now)
        .order_by(Monitor.next_check_at)
        .limit(limit)
        .with_for_update(skip_locked=True)  # safe if two dispatchers ever run at once
    ).all()
    for monitor in monitors:
        monitor.next_check_at = now + timedelta(seconds=monitor.interval_seconds)
    db.commit()
    return [m.id for m in monitors]


def run_check(
    db: Session,
    monitor_id: uuid.UUID,
    client: httpx.Client | None = None,
    resolver: Resolver = resolve_host,
) -> tuple[str, str] | None:
    """Check one monitor end to end. Returns (old_status, new_status), or None if skipped."""
    monitor = db.get(Monitor, monitor_id)
    if monitor is None or not monitor.is_active:
        return None

    owns_client = client is None
    client = client or httpx.Client()
    try:
        outcome = perform_check(monitor, client, resolver)
    finally:
        if owns_client:
            client.close()

    old, new = apply_outcome(db, monitor, outcome)
    if old != new:
        logger.info("Monitor %s changed status: %s -> %s", monitor.id, old, new)
    return old, new
