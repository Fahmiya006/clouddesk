"""Logging setup: one consistent format for every log line in the app."""

import logging
import sys

LOG_FORMAT = "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"


def setup_logging(level: str = "INFO") -> None:
    """Configure the root logger to print to the console (stdout).

    Docker collects whatever a container prints, so logging to stdout is the
    standard approach for containerised apps.
    """
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(logging.Formatter(LOG_FORMAT))

    root = logging.getLogger()
    root.handlers.clear()  # avoid duplicate lines if called twice
    root.addHandler(handler)
    root.setLevel(level)
