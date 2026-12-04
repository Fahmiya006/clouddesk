"""Extra cleaning before anything leaves our servers for an outside AI service.

Step 1 reuses the normal log redaction (passwords, tokens, API keys, JWTs, DB URLs).
Step 2 also hides things that are fine in our own logs but shouldn't go to a third
party: email addresses, IP addresses and URL query strings.
"""

import re
from typing import Any

from app.core.redaction import MASK, redact

EXTRA = [
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}"), "<email>"),
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<ip>"),
    (re.compile(r"\b(?:[0-9a-fA-F]{1,4}:){3,7}[0-9a-fA-F]{1,4}\b"), "<ip>"),
    (re.compile(r"(https?://[^\s?#]+)\?[^\s#]*"), r"\1?" + MASK),
]
MAX_TEXT = 300


def scrub_text(text: str, limit: int = MAX_TEXT) -> str:
    text = redact(text)
    for pattern, replacement in EXTRA:
        text = pattern.sub(replacement, text)
    return text[:limit]


def scrub(value: Any, _depth: int = 0) -> Any:
    """Scrub every string in nested data (keys with secret-like names become ****)."""
    value = redact(value)
    if _depth > 5:
        return MASK
    if isinstance(value, str):
        return scrub_text(value)
    if isinstance(value, dict):
        return {k: scrub(v, _depth + 1) for k, v in list(value.items())[:20]}
    if isinstance(value, list):
        return [scrub(v, _depth + 1) for v in value[:20]]
    return value
