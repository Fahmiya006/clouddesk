"""Rule-based root-cause analyzer: the free, offline fallback when no AI key is set.

It works like a checklist an experienced engineer runs through:
each rule looks at the alerts, metrics, uptime checks and logs, and if it matches
it proposes a cause, a fix, and the evidence it saw. The rule with the strongest
evidence wins. No internet, no AI: same input -> same answer.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field


@dataclass
class Finding:
    root_cause: str
    suggested_fix: list[str]
    confidence: str  # low | medium | high
    evidence: list[str] = field(default_factory=list)
    score: int = 0  # how strong the match is; the highest score wins


LOG_PATTERNS: list[tuple[str, re.Pattern]] = [
    ("out_of_memory", re.compile(r"out of memory|oom[- ]?kill|cannot allocate memory", re.I)),
    ("disk_full", re.compile(r"no space left|disk (is )?full|quota exceeded", re.I)),
    ("connection_refused", re.compile(r"connection refused|econnrefused", re.I)),
    ("timeout", re.compile(r"timed? ?out|timeout", re.I)),
    ("tls", re.compile(r"ssl|tls|certificate", re.I)),
    ("dns", re.compile(r"name (not known|resolution)|nxdomain|dns", re.I)),
    ("too_many_files", re.compile(r"too many open files|emfile", re.I)),
    ("database", re.compile(r"deadlock|too many connections|database|postgres|mysql", re.I)),
]


def _alert_metrics(ctx: dict) -> set[str]:
    return {a.get("metric") for a in ctx.get("alerts", [])}


def _log_hits(ctx: dict) -> dict[str, list[str]]:
    hits: dict[str, list[str]] = {}
    texts = [log.get("message", "") for log in ctx.get("logs", [])]
    texts += [c.get("error") or "" for c in (ctx.get("checks") or {}).get("recent_checks", [])]
    for text in texts:
        for name, pattern in LOG_PATTERNS:
            if text and pattern.search(text):
                hits.setdefault(name, []).append(text[:160])
    return hits


def _metric(ctx: dict, name: str, agg: str = "max") -> float | None:
    metrics = ctx.get("metrics") or {}
    latest = (metrics.get("latest") or {}).get(name)
    values = [v for v in (metrics.get(f"{name}_{agg}"), latest) if v is not None]
    return max(values) if values else None


def _quote(lines: list[str]) -> list[str]:
    return [f'Log: "{line}"' for line in lines[:2]]


# --- Server rules -------------------------------------------------------------------


def server_offline(ctx, hits):
    if "server_offline" not in _alert_metrics(ctx):
        return None
    last = (ctx.get("metrics") or {}).get("last_report_at")
    return Finding(
        "The server stopped sending data: the machine is down, the CloudDesk agent "
        "stopped, or the network between them is broken.",
        [
            "Check whether the machine is running (cloud console or ping).",
            "If it is up, restart the agent: sudo systemctl restart clouddesk-agent",
            "Check the agent's logs: journalctl -u clouddesk-agent -n 100",
            "Make sure outbound HTTPS from the server to CloudDesk is allowed.",
        ],
        "high",
        ["An offline alert fired for this server."]
        + ([f"Last report received at {last}."] if last else ["No metrics received at all."]),
        90,
    )


def disk_full(ctx, hits):
    disk = _metric(ctx, "disk_percent")
    if not ("disk_full" in hits or (disk is not None and disk >= 90)):
        return None
    return Finding(
        "The disk is (almost) full, so programs can't write files, logs or database data.",
        [
            "Find what is using space: sudo du -xh / | sort -h | tail -20",
            "Delete or compress old logs: sudo journalctl --vacuum-time=7d",
            "Clean package and container caches (apt clean, docker system prune).",
            "Set up log rotation, or grow the disk if usage is legitimate.",
        ],
        "high" if disk is not None and disk >= 95 else "medium",
        ([f"Disk usage peaked at {disk}%."] if disk is not None else [])
        + _quote(hits.get("disk_full", [])),
        80 + (10 if disk is not None and disk >= 95 else 0),
    )


def memory_exhausted(ctx, hits):
    mem = _metric(ctx, "memory_percent")
    if not ("out_of_memory" in hits or (mem is not None and mem >= 90)):
        return None
    return Finding(
        "The server ran out of memory. A process is using far more RAM than usual "
        "(often a memory leak or a traffic spike), and the system may be killing programs.",
        [
            "See which processes use the most memory: ps aux --sort=-%mem | head",
            "Check for out-of-memory kills: dmesg -T | grep -i oom",
            "Restart the leaking service to recover now, then look for the leak.",
            "Add memory limits or more RAM / swap if the load is legitimate.",
        ],
        "high" if "out_of_memory" in hits else "medium",
        ([f"Memory usage peaked at {mem}%."] if mem is not None else [])
        + _quote(hits.get("out_of_memory", [])),
        75 + (15 if "out_of_memory" in hits else 0),
    )


def cpu_saturated(ctx, hits):
    cpu = _metric(ctx, "cpu_percent")
    if cpu is None or cpu < 85:
        return None
    load = _metric(ctx, "load_1m")
    return Finding(
        "The CPU is overloaded: a process is stuck in a busy loop, or there is more "
        "work (traffic, background jobs) than the server can handle.",
        [
            "Find the busiest processes: top -o %CPU (or htop).",
            "Check for runaway jobs, cron tasks or a recent deployment.",
            "Restart the stuck process, or scale out / move to a bigger instance.",
        ],
        "medium",
        [f"CPU usage peaked at {cpu}%."] + ([f"1-minute load reached {load}."] if load else []),
        60 + int(cpu - 85),
    )


# --- Application (uptime monitor) rules ---------------------------------------------------


def _checks(ctx) -> list[dict]:
    return (ctx.get("checks") or {}).get("recent_checks", [])


def app_errors(ctx, hits):
    failed = [c for c in _checks(ctx) if not c.get("up")]
    if not failed:
        return None
    codes = [c["status_code"] for c in failed if c.get("status_code")]
    errors = " ".join(c.get("error") or "" for c in failed).lower()
    evidence = [f"{len(failed)} of the last {len(_checks(ctx))} checks failed."]

    if any(500 <= code < 600 for code in codes):
        code = next(code for code in codes if 500 <= code < 600)
        evidence.append(f"The application answered with HTTP {code}.")
        if code in (502, 503, 504):
            return Finding(
                "The web server or load balancer is up, but the application behind it "
                "is not answering (crashed, restarting, or overloaded).",
                [
                    "Check that the application process/container is running.",
                    "Look at the application's own logs for a crash or startup error.",
                    "Restart it, and check recent deployments or config changes.",
                ],
                "high",
                evidence,
                85,
            )
        return Finding(
            "The application is running but failing with internal errors (HTTP 5xx), "
            "usually a bug, a bad deployment, or a failing dependency such as the database.",
            [
                "Read the application's error log around the incident start time.",
                "Roll back the most recent deployment if it lines up with the start.",
                "Check that its database and other dependencies are reachable.",
            ],
            "medium",
            evidence + _quote(hits.get("database", [])),
            80,
        )
    if "tls" in hits or "certificate" in errors or "ssl" in errors:
        return Finding(
            "The HTTPS certificate is invalid or expired, so secure connections fail.",
            [
                "Check the certificate's expiry date in a browser or with openssl s_client.",
                "Renew it (e.g. certbot renew) and reload the web server.",
                "Turn on automatic renewal so it doesn't happen again.",
            ],
            "high",
            evidence + _quote(hits.get("tls", [])),
            85,
        )
    if "dns" in hits or "name" in errors:
        return Finding(
            "The domain name could not be resolved (DNS problem).",
            [
                "Check the DNS records for the domain (dig <domain>).",
                "Check the domain hasn't expired and the nameservers are correct.",
            ],
            "medium",
            evidence + _quote(hits.get("dns", [])),
            75,
        )
    if "connection_refused" in hits or "refused" in errors or "connection failed" in errors:
        return Finding(
            "Nothing is accepting connections on the application's address: the service "
            "is stopped, crashed, or a firewall is blocking the port.",
            [
                "Check the service is running (systemctl status / docker ps).",
                "Check it listens on the expected port: ss -ltnp",
                "Check recent firewall or security-group changes.",
            ],
            "high",
            evidence + _quote(hits.get("connection_refused", [])),
            85,
        )
    if "timeout" in hits or "timeout" in errors:
        return Finding(
            "The application is too slow to answer and requests time out, usually because "
            "it is overloaded or waiting on a slow database or external service.",
            [
                "Check the server's CPU and memory, and the database's slow queries.",
                "Look for long-running requests or a stuck dependency in the app logs.",
                "Scale up, or add caching / a queue for heavy work.",
            ],
            "medium",
            evidence + _quote(hits.get("timeout", [])),
            75,
        )
    if any(400 <= code < 500 for code in codes):
        code = next(code for code in codes if 400 <= code < 500)
        evidence.append(f"The application answered with HTTP {code}.")
        return Finding(
            "The application answers, but with an unexpected status: the monitored URL "
            "moved, now needs a login, or the expected status code is out of date.",
            [
                "Open the monitored URL in a browser to see what it returns.",
                "Update the monitor's URL or expected status codes if this is intended.",
                "Check recent changes to routing, authentication or the firewall.",
            ],
            "medium",
            evidence,
            70,
        )
    return Finding(
        "The application stopped responding to uptime checks.",
        [
            "Open the application in a browser to confirm it is down.",
            "Check that its process/container and host are running.",
            "Review its logs and any recent deployment.",
        ],
        "low",
        evidence,
        40,
    )


def slow_responses(ctx, hits):
    if "response_time_ms" not in _alert_metrics(ctx):
        return None
    times = [c["response_ms"] for c in _checks(ctx) if c.get("response_ms")]
    evidence = ["A response-time alert fired."]
    if times:
        evidence.append(f"Recent response times went up to {max(times)} ms.")
    return Finding(
        "The application is responding slowly, usually from high load, slow database "
        "queries, or a slow external service.",
        [
            "Check the server's CPU/memory and the database's slow query log.",
            "Look for a recent deployment or traffic spike at the start time.",
            "Add caching or scale out if the load is legitimate.",
        ],
        "medium",
        evidence,
        55,
    )


def fallback(ctx, hits):
    evidence = [a["message"] for a in ctx.get("alerts", [])[:2] if a.get("message")]
    for name, lines in hits.items():
        evidence += _quote(lines[:1])
        if name == "too_many_files":
            evidence.append("The logs mention 'too many open files' (raise ulimit -n).")
    return Finding(
        "There isn't enough data to pin down a single cause. The alert itself is the best "
        "clue: " + (ctx["incident"]["title"] if ctx.get("incident") else "see the alerts") + ".",
        [
            "Open the server or application page and look at the charts around the start time.",
            "Search the logs for errors in the 15 minutes before the incident.",
            "Check for deployments or configuration changes at that time.",
        ],
        "low",
        evidence[:4],
        10,
    )


RULES: list[Callable[[dict, dict], Finding | None]] = [
    server_offline,
    disk_full,
    memory_exhausted,
    cpu_saturated,
    app_errors,
    slow_responses,
    fallback,
]


def analyze(ctx: dict) -> Finding:
    """Run every rule and return the best match (the fallback always matches)."""
    hits = _log_hits(ctx)
    findings = [f for rule in RULES if (f := rule(ctx, hits)) is not None]
    return max(findings, key=lambda f: f.score)
