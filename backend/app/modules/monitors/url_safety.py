"""Protects against SSRF (Server-Side Request Forgery).

Users give us URLs that OUR servers will call. Without checks, someone could
enter http://localhost:5432 or http://169.254.169.254/ (cloud secrets) and make
CloudDesk attack itself.

Two layers:
1. When a monitor is saved: reject internal-looking URLs, including tricky
   spellings of IP addresses (127.1, 0177.0.0.1, 0x7f.0.0.1, ::ffff:127.0.0.1),
   and host names whose DNS answer is a private address.
2. Before every check (checker.py): resolve again, refuse private addresses,
   and connect to exactly the address we checked ("IP pinning").
"""

import ipaddress
import re
import socket
from urllib.parse import urlsplit

ALLOWED_SCHEMES = {"http", "https"}
ALLOWED_PORTS = {None, 80, 443, 8080, 8443}
BLOCKED_HOST_SUFFIXES = (".localhost", ".local", ".internal", ".lan", ".home.arpa")
# Host names made only of digits, dots and hex markers are IP addresses in disguise.
NUMERIC_HOST = re.compile(r"^(0x[0-9a-f]+|[0-9]+)(\.(0x[0-9a-f]+|[0-9]+)){0,3}$", re.IGNORECASE)

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


def resolve_host(host: str, port: int) -> list[str]:
    """All IP addresses a host name points to (IPv4 and IPv6)."""
    infos = socket.getaddrinfo(host, port, proto=socket.IPPROTO_TCP)
    return sorted({info[4][0] for info in infos})


def parse_ip(host: str) -> IPAddress | None:
    """Return the IP address a host string really means, or None if it's a name."""
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        pass
    if NUMERIC_HOST.match(host):
        try:
            # inet_aton understands the legacy short/octal/hex forms browsers and
            # HTTP libraries also accept, e.g. "127.1" -> 127.0.0.1
            return ipaddress.IPv4Address(socket.inet_aton(host))
        except OSError:
            raise ValueError("Invalid IP address.") from None
    return None


def is_public_ip(ip: IPAddress) -> bool:
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
        ip = ip.ipv4_mapped  # "::ffff:127.0.0.1" is really 127.0.0.1
    return ip.is_global


def validate_monitor_url(url: str, resolve: bool = True) -> str:
    """Return the cleaned URL, or raise ValueError with a user-friendly message.

    resolve=True also looks up the host name in DNS and rejects private answers.
    (If the lookup fails, e.g. no internet, the URL is allowed; the checker
    re-checks before every request and records the failure.)
    """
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

    ip = parse_ip(host)
    if ip is not None:
        if not is_public_ip(ip):
            raise ValueError("Private, loopback and reserved IP addresses are not allowed.")
        return url
    if "." not in host:
        raise ValueError("Use a full public host name, e.g. example.com.")

    if resolve:
        try:
            addresses = resolve_host(host, port or 443)
        except OSError:
            return url
        if any(not is_public_ip(ipaddress.ip_address(a.split("%")[0])) for a in addresses):
            raise ValueError("This host name points to a private or internal address.")
    return url
