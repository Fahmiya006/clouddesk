"""Logging setup: one consistent format for every log line, with secrets removed.

LOG_FORMAT=text (default) prints readable lines; LOG_FORMAT=json prints one JSON
object per line, which log tools (Loki, CloudWatch, Datadog...) can search.
"""

import json
import logging
import sys
from datetime import UTC, datetime

from app.core.redaction import redact_text

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


class RedactingFilter(logging.Filter):
    """Scrubs passwords, tokens and keys from every log message (and its traceback)."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = redact_text(record.getMessage())
        record.args = None
        return True


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        data = {
            "timestamp": datetime.fromtimestamp(record.created, UTC).isoformat(),
            "level": record.levelname.lower(),
            "logger": record.name,
            "message": record.getMessage(),
        }
        if record.exc_info:
            data["exception"] = redact_text(self.formatException(record.exc_info))
        return json.dumps(data)


class TextFormatter(logging.Formatter):
    def formatException(self, ei) -> str:  # noqa: N802 (name defined by logging)
        return redact_text(super().formatException(ei))


def setup_logging(level: str = "INFO", fmt: str = "text") -> None:
    """Configure the root logger to print to the console (stdout).

    Docker collects whatever a container prints, so logging to stdout is the
    standard approach for containerised apps.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter() if fmt == "json" else TextFormatter(LOG_FORMAT))
    handler.addFilter(RedactingFilter())

    root = logging.getLogger()
    root.handlers.clear()  # avoid duplicate lines if called twice
    root.addHandler(handler)
    root.setLevel(level)
