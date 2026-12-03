"""Removes secrets from text and data before it is logged or stored.

Logs are read by many people and copied to many places, so they must never
contain passwords, tokens or API keys.
"""

import re
from typing import Any

MASK = "****"
SENSITIVE_KEY = re.compile(
    r"pass(word)?|secret|token|authorization|api[_-]?key|cookie|session|credential", re.I
)
PATTERNS = [
    (re.compile(r"cd_(agent|user)_[A-Za-z0-9_\-]{6,}"), r"cd_\1_" + MASK),  # our API keys
    (re.compile(r"(?i)\b(bearer|basic)\s+[A-Za-z0-9._~+/=\-]+"), r"\1 " + MASK),
    (re.compile(r"eyJ[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+\.[A-Za-z0-9_\-]+"), MASK),  # JWTs
    (
        re.compile(r"(?i)\b(password|passwd|pwd|secret|token|api_key|apikey)=([^&\s]+)"),
        r"\1=" + MASK,
    ),
    (re.compile(r"(?i)(postgres(?:ql)?(?:\+\w+)?://[^:/\s]+:)[^@\s]+@"), r"\1" + MASK + "@"),
]


def redact_text(text: str) -> str:
    for pattern, replacement in PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def redact(value: Any, _depth: int = 0) -> Any:
    """Redact strings, and values under sensitive-looking keys, in nested data."""
    if _depth > 10:
        return MASK
    if isinstance(value, str):
        return redact_text(value)
    if isinstance(value, dict):
        return {
            k: MASK if SENSITIVE_KEY.search(str(k)) else redact(v, _depth + 1)
            for k, v in value.items()
        }
    if isinstance(value, list | tuple):
        return [redact(v, _depth + 1) for v in value]
    return value
