"""Command-line entry point: `clouddesk-agent` or `python -m clouddesk_agent`.

Exit codes: 0 = stopped normally, 1 = bad configuration, 2 = agent key refused.
"""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
import threading

from . import __version__
from .agent import AuthError, build_agent
from .collector import host_info
from .config import ConfigError, load_config, read_env_file
from .logging_setup import setup_logging

log = logging.getLogger("clouddesk_agent")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="clouddesk-agent", description=__doc__)
    parser.add_argument("--env-file", help="read CLOUDDESK_* settings from this KEY=VALUE file")
    parser.add_argument("--once", action="store_true", help="collect and send one cycle, then exit")
    parser.add_argument("--print", action="store_true", dest="print_only",
                        help="print what would be sent and exit (no network, no key needed)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)

    if args.print_only:
        import json

        from .collector import MetricsCollector
        collector = MetricsCollector()
        threading.Event().wait(1)  # so CPU % and network rates have a time window
        preview = {"heartbeat": host_info(), "metrics_point": collector.collect()}
        print(json.dumps(preview, indent=2))
        return 0

    env = dict(os.environ)
    if args.env_file:
        env = {**read_env_file(args.env_file), **env}  # real env vars win over the file
    try:
        config = load_config(env)
    except ConfigError as exc:
        setup_logging()
        log.error("invalid configuration", extra={"fields": {"reason": str(exc)}})
        return 1
    setup_logging(config.log_level)

    if os.name == "posix" and os.geteuid() == 0:
        log.warning("running as root is not needed; use a dedicated unprivileged user")

    stop = threading.Event()
    for sig in (signal.SIGTERM, signal.SIGINT):  # systemd stop / Ctrl+C
        signal.signal(sig, lambda *_: stop.set())

    agent = build_agent(config, stop)
    try:
        if args.once:
            agent.collector.collect()  # prime rates; next reading below is the real one
            stop.wait(1)
            agent.run_once()
        else:
            agent.run()
    except AuthError as exc:
        log.error("stopping: agent key refused; create or rotate the key in CloudDesk",
                  extra={"fields": {"reason": str(exc)}})
        return 2
    finally:
        agent.sender.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
