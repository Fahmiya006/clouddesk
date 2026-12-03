"""Protects against SSRF (Server-Side Request Forgery).

Users give us URLs that OUR servers will call. Without checks, someone could
enter http://localhost:5432 or http://169.254.169.254/ (cloud secrets) and make
CloudDesk attack itself. Here we reject obviously internal targets when a
monitor is saved. The checker will ALSO re-check the resolved IP address before
every request (next phase), because a public hostname can point to a private IP.
"""

import ipaddress
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")


def validate_monitor_url(url: str) -> str:
    """Return the cleaned URL, or raise ValueError with a user-friendly message."""
    url = url.strip()
    if len(url) > 2048:
        raise ValueError("URL is too long (max 2048 characters).")

    parts = urlsplit(url)
    if parts.scheme.lower() not in ALLOWED_SCHEMES:
        raise ValueError("URL must start with http:// or https://.")
    if parts.username or parts.password:
        raise ValueError("URLs with a username or password are not allowed.")
    try:
        port = parts.port
    except ValueError as exc:
        raise ValueError("URL has an invalid port.") from exc
    if port not in ALLOWED_PORTS:
        raise ValueError("Only ports 80, 443, 8080 and 8443 are allowed.")

    host = (parts.hostname or "").rstrip(".").lower()
    if not host:
        raise ValueError("URL must include a host name.")
    if host == "localhost" or host.endswith(BLOCKED_HOST_SUFFIXES):
        raise ValueError("Internal host names are not allowed.")

    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None  # a host name, not an IP address
    if ip is not None and not ip.is_global:
        raise ValueError("Private, loopback and reserved IP addresses are not allowed.")
    if ip is None and "." not in host:
        raise ValueError("Use a full public host name, e.g. example.com.")

    return url
