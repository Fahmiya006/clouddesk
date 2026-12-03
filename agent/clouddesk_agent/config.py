"""Configuration: reads settings from environment variables (and an optional env file).

Why environment variables? systemd and Docker both pass them in natively, and they keep
the agent key out of the command line (where any user could see it with `ps`).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlparse

KEY_PREFIX = "cd_agent_"
MAX_BATCH_POINTS = 100  # limit set by the API (API_DESIGN.md section 2.7)


class ConfigError(ValueError):
    """Raised when a setting is missing or invalid. The message says which one."""


@dataclass(frozen=True)
class Config:
    api_url: str  # base URL, e.g. https://clouddesk.example.com (no /api/v1)
    agent_key: str = ""
    interval_seconds: float = 30.0  # how often to collect metrics
    heartbeat_seconds: float = 300.0  # how often to send host info
    disk_path: str = "/"  # which disk to report utilisation for
    max_buffer_points: int = 1000  # points kept in memory while the API is unreachable
    request_timeout: float = 10.0
    max_retries: int = 5  # attempts per request before giving up until the next cycle
    ca_bundle: str | None = None  # custom CA file for self-signed/private CAs
    log_level: str = "INFO"

    def __repr__(self) -> str:  # never print the secret, even by accident
        return (f"Config(api_url={self.api_url!r}, agent_key='***', "
                f"interval={self.interval_seconds})")


def _is_local_host(host: str | None) -> bool:
    return host in {"localhost", "127.0.0.1", "::1"}


def read_env_file(path: str | Path) -> dict[str, str]:
    """Parse a simple KEY=VALUE file (same format systemd's EnvironmentFile uses)."""
    values: dict[str, str] = {}
    for raw in Path(path).read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[key.strip()] = value.strip().strip('"').strip("'")
    return values


def load_config(env: dict[str, str] | None = None) -> Config:
    """Build a Config from environment variables and validate it."""
    env = dict(os.environ if env is None else env)

    def get(name: str, default: str | None = None) -> str | None:
        value = env.get(f"CLOUDDESK_{name}")
        return value if value not in (None, "") else default

    def number(name: str, default: float, minimum: float, cast=float):
        raw = get(name)
        if raw is None:
            return cast(default)
        try:
            value = cast(raw)
        except ValueError:
            raise ConfigError(f"CLOUDDESK_{name} must be a number, got {raw!r}") from None
        if value < minimum:
            raise ConfigError(f"CLOUDDESK_{name} must be at least {minimum}")
        return value

    api_url = get("API_URL")
    if not api_url:
        raise ConfigError("CLOUDDESK_API_URL is required, e.g. https://clouddesk.example.com")
    parsed = urlparse(api_url)
    if parsed.scheme == "http" and not _is_local_host(parsed.hostname):
        if get("ALLOW_INSECURE_HTTP", "false").lower() != "true":
            raise ConfigError(
                "CLOUDDESK_API_URL must use https:// so the agent key is encrypted in transit "
                "(plain http is only allowed for localhost)."
            )
    elif parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise ConfigError(f"CLOUDDESK_API_URL is not a valid URL: {api_url!r}")

    # The key can come from a file (preferred: file permissions protect it) or directly.
    key = get("AGENT_KEY")
    key_file = get("AGENT_KEY_FILE")
    if key_file:
        try:
            key = Path(key_file).read_text(encoding="utf-8").strip()
        except OSError as exc:
            raise ConfigError(f"Cannot read CLOUDDESK_AGENT_KEY_FILE: {exc.strerror}") from None
    if not key:
        raise ConfigError("Set CLOUDDESK_AGENT_KEY or CLOUDDESK_AGENT_KEY_FILE")
    if not key.startswith(KEY_PREFIX):
        raise ConfigError(f"The agent key should start with '{KEY_PREFIX}'")

    log_level = get("LOG_LEVEL", "INFO").upper()
    if log_level not in {"DEBUG", "INFO", "WARNING", "ERROR"}:
        raise ConfigError("CLOUDDESK_LOG_LEVEL must be DEBUG, INFO, WARNING or ERROR")

    return Config(
        api_url=api_url.rstrip("/"),
        agent_key=key,
        interval_seconds=number("INTERVAL_SECONDS", 30, 5),
        heartbeat_seconds=number("HEARTBEAT_SECONDS", 300, 30),
        disk_path=get("DISK_PATH", "/"),
        max_buffer_points=number("MAX_BUFFER_POINTS", 1000, 10, int),
        request_timeout=number("REQUEST_TIMEOUT", 10, 1),
        max_retries=number("MAX_RETRIES", 5, 1, int),
        ca_bundle=get("CA_BUNDLE"),
        log_level=log_level,
    )
