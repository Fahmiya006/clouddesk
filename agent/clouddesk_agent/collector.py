"""Collector: reads system metrics with psutil.

Privacy: we only read machine-wide numbers (percentages, byte counters, uptime) and the
hostname/OS name. We never read process lists, command lines, usernames, file contents,
IP/MAC addresses or environment variables. Everything here works as a normal user (no root).
"""

from __future__ import annotations

import platform
import socket
import time
from datetime import datetime, timezone

import psutil

from . import __version__


class MetricsCollector:
    """Collects one metric point per call to collect().

    Network numbers are *rates* (bytes per second), so we remember the previous
    counter reading and divide the difference by the elapsed time.
    """

    def __init__(self, disk_path: str = "/", clock=time.monotonic):
        self.disk_path = disk_path
        self._clock = clock
        self._last_net: tuple[float, int, int] | None = None
        # The first cpu_percent(None) call always returns 0.0, so "prime" it now.
        psutil.cpu_percent(interval=None)
        self._read_net()

    def _read_net(self) -> tuple[int, int] | None:
        counters = psutil.net_io_counters(pernic=False)
        if counters is None:  # no network interfaces
            return None
        now = self._clock()
        previous = self._last_net
        self._last_net = (now, counters.bytes_recv, counters.bytes_sent)
        if previous is None:
            return None
        elapsed = now - previous[0]
        recv = counters.bytes_recv - previous[1]
        sent = counters.bytes_sent - previous[2]
        if elapsed < 1 or recv < 0 or sent < 0:  # too soon to be meaningful, or counters reset
            return None
        return int(recv / elapsed), int(sent / elapsed)

    def collect(self) -> dict:
        """Return one point in the shape the ingest API expects (API_DESIGN.md 2.7)."""
        net = self._read_net()
        try:
            load_1m = round(psutil.getloadavg()[0], 2)
        except (AttributeError, OSError):
            load_1m = None
        return {
            "recorded_at": utc_now_iso(),
            "cpu_percent": round(psutil.cpu_percent(interval=None), 1),
            "memory_percent": round(psutil.virtual_memory().percent, 1),
            "disk_percent": round(psutil.disk_usage(self.disk_path).percent, 1),
            "load_1m": load_1m,
            "net_in_bytes_per_sec": net[0] if net else None,
            "net_out_bytes_per_sec": net[1] if net else None,
        }


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def os_name() -> str:
    """A friendly OS name such as 'Ubuntu 24.04.1 LTS' (falls back to e.g. 'Linux')."""
    try:
        release = platform.freedesktop_os_release()  # reads /etc/os-release
        return release.get("PRETTY_NAME") or release.get("NAME") or platform.system()
    except (OSError, AttributeError):
        return platform.system()


def host_info() -> dict:
    """Body for the heartbeat endpoint (agreed with the backend thread)."""
    return {
        "hostname": socket.gethostname(),
        "os": os_name(),
        "agent_version": __version__,
        "uptime_seconds": int(time.time() - psutil.boot_time()),
        "os_details": {
            "system": platform.system(),
            "release": platform.release(),  # kernel version
            "machine": platform.machine(),  # e.g. x86_64
        },
    }
