"""Smart alert correlation (live) and the noise-reduction report (analytics).

Live: when a critical alert fires and its own server/application has no open incident,
find_correlated_incident() looks for an open incident it belongs to (see clustering.py
for the rules), so a storm of related alerts becomes ONE incident instead of many.

Every query filters by org_id: alerts are never grouped across organisations.
"""

import uuid
from datetime import datetime, timedelta

import pandas as pd
from sqlalchemy import func, literal, select
from sqlalchemy.orm import Session

from app.modules.alerts.models import Alert, AlertRule
from app.modules.correlation.clustering import (
    MIN_CORRELATION,
    WINDOW,
    Target,
    cluster_alerts,
    compression_ratio,
    host_of,
    metric_correlation,
    structural_reason,
)
from app.modules.incidents.models import Incident
from app.modules.monitors.models import Monitor
from app.modules.servers.models import MetricPoint, Server

ACTIVE = ("open", "acknowledged")
METRIC_LOOKBACK = timedelta(minutes=15)  # how far back to compare CPU/memory movement
METRIC_BUCKET = timedelta(minutes=1)
MAX_REPORT_ALERTS = 20_000
TOP_NOISY = 5


# --- Targets --------------------------------------------------------------------------


def _server_target(server: Server) -> Target:
    hosts = {h.lower() for h in (server.hostname, server.name) if h}
    return Target("server", server.id, frozenset(server.tags or []), frozenset(hosts))


def _monitor_target(monitor: Monitor) -> Target:
    host = host_of(monitor.url)
    return Target("monitor", monitor.id, frozenset(), frozenset({host} if host else set()))


def load_targets(
    db: Session, org_id: uuid.UUID, server_ids: set, monitor_ids: set
) -> dict[tuple[str, uuid.UUID], Target]:
    targets: dict[tuple[str, uuid.UUID], Target] = {}
    if server_ids:
        for s in db.scalars(
            select(Server).where(Server.org_id == org_id, Server.id.in_(server_ids))
        ):
            targets[("server", s.id)] = _server_target(s)
    if monitor_ids:
        for m in db.scalars(
            select(Monitor).where(Monitor.org_id == org_id, Monitor.id.in_(monitor_ids))
        ):
            targets[("monitor", m.id)] = _monitor_target(m)
    return targets


def _key(server_id, monitor_id) -> tuple[str, uuid.UUID]:
    return ("server", server_id) if server_id else ("monitor", monitor_id)


# --- Metric correlation -------------------------------------------------------------------


def _metric_frame(db: Session, org_id: uuid.UUID, server_ids: list, now: datetime) -> pd.DataFrame:
    start = now - METRIC_LOOKBACK
    t = func.date_bin(literal(METRIC_BUCKET), MetricPoint.recorded_at, literal(start)).label("t")
    rows = db.execute(
        select(
            MetricPoint.server_id,
            t,
            func.avg(MetricPoint.cpu_percent),
            func.avg(MetricPoint.memory_percent),
        )
        .where(
            MetricPoint.org_id == org_id,
            MetricPoint.server_id.in_(server_ids),
            MetricPoint.recorded_at >= start,
            MetricPoint.recorded_at <= now,
        )
        .group_by(MetricPoint.server_id, t)
    ).all()
    return pd.DataFrame(rows, columns=["server_id", "t", "cpu_percent", "memory_percent"])


def metrics_move_together(frame: pd.DataFrame, a: uuid.UUID, b: uuid.UUID) -> str | None:
    """'cpu moved together (r=0.93)' if two servers' CPU or memory are strongly correlated."""
    if frame.empty:
        return None
    for metric in ("cpu_percent", "memory_percent"):
        series = {
            sid: frame[frame.server_id == sid].set_index("t")[metric].astype(float)
            for sid in (a, b)
        }
        r = metric_correlation(series[a], series[b])
        if r is not None and r >= MIN_CORRELATION:
            name = "CPU" if metric == "cpu_percent" else "memory"
            return f"{name} moved together (correlation {r:.2f})"
    return None


# --- Live grouping --------------------------------------------------------------------------


def find_correlated_incident(
    db: Session, alert: Alert, server_id: uuid.UUID | None, monitor_id: uuid.UUID | None
) -> tuple[Incident, str] | None:
    """An open incident this new alert belongs to, and why; or None to open a new one."""
    now = alert.started_at
    org_id = alert.org_id
    rows = db.execute(
        select(Incident, Alert, AlertRule)
        .join(Alert, Alert.incident_id == Incident.id)
        .join(AlertRule, AlertRule.id == Alert.rule_id)
        .where(
            Incident.org_id == org_id,
            Alert.org_id == org_id,
            Incident.status.in_(ACTIVE),
            Alert.id != alert.id,
            (Alert.started_at >= now - WINDOW) | (Alert.status == "firing"),
        )
        .order_by(Incident.created_at, Alert.started_at)
    ).all()
    if not rows:
        return None

    new_key = _key(server_id, monitor_id)
    keys = {new_key} | {_key(r.server_id, r.monitor_id) for _, _, r in rows}
    targets = load_targets(
        db,
        org_id,
        {k[1] for k in keys if k[0] == "server"},
        {k[1] for k in keys if k[0] == "monitor"},
    )
    new = targets.get(new_key)
    if new is None:
        return None
    servers = [k[1] for k in keys if k[0] == "server"]
    metrics = None  # loaded only if needed

    for incident, other, rule in rows:
        other_key = _key(rule.server_id, rule.monitor_id)
        target = targets.get(other_key)
        if target is None:
            continue
        recent = other.started_at >= now - WINDOW
        if other_key == new_key:
            return incident, "same target already in this incident"
        if not recent:
            continue
        reason = structural_reason(new, target)
        if reason is None and new.kind == target.kind == "server":
            if metrics is None:
                metrics = _metric_frame(db, org_id, servers, now)
            reason = metrics_move_together(metrics, new.id, target.id)
        if reason:
            return incident, reason
    return None


# --- Noise reduction report -------------------------------------------------------------------


def _alerts_frame(db: Session, org_id: uuid.UUID, start: datetime, end: datetime) -> pd.DataFrame:
    rows = db.execute(
        select(
            Alert.id,
            Alert.started_at,
            Alert.resolved_at,
            Alert.severity,
            Alert.incident_id,
            AlertRule.server_id,
            AlertRule.monitor_id,
            func.coalesce(Server.name, Monitor.name).label("target_name"),
        )
        .join(AlertRule, AlertRule.id == Alert.rule_id)
        .outerjoin(Server, Server.id == AlertRule.server_id)
        .outerjoin(Monitor, Monitor.id == AlertRule.monitor_id)
        .where(Alert.org_id == org_id, Alert.started_at >= start, Alert.started_at < end)
        .order_by(Alert.started_at)
        .limit(MAX_REPORT_ALERTS)
    ).all()
    columns = [
        "id", "started_at", "resolved_at", "severity", "incident_id",
        "server_id", "monitor_id", "target_name",
    ]  # fmt: skip
    frame = pd.DataFrame(rows, columns=columns)
    if not frame.empty:
        frame["started_at"] = pd.to_datetime(frame["started_at"], utc=True)
        frame["resolved_at"] = pd.to_datetime(frame["resolved_at"], utc=True)
    return frame


def noise_report(db: Session, org_id: uuid.UUID, start: datetime, end: datetime) -> dict:
    alerts = _alerts_frame(db, org_id, start, end)
    incidents = db.execute(
        select(Incident.id, Incident.created_at, Incident.resolved_at).where(
            Incident.org_id == org_id, Incident.created_at >= start, Incident.created_at < end
        )
    ).all()
    incident_ids = {i.id for i in incidents}
    resolve_seconds = [
        (i.resolved_at - i.created_at).total_seconds() for i in incidents if i.resolved_at
    ]

    raw = len(alerts)
    linked = int(alerts["incident_id"].isin(incident_ids).sum()) if raw else 0
    groups, top = 0, []
    if raw:
        keys = alerts.apply(lambda r: _key(r.server_id, r.monitor_id), axis=1)
        targets = load_targets(
            db,
            org_id,
            {k[1] for k in keys if k[0] == "server"},
            {k[1] for k in keys if k[0] == "monitor"},
        )
        alerts["target"] = [targets.get(k, Target(k[0], k[1])) for k in keys]
        groups = int(cluster_alerts(alerts[["id", "started_at", "target"]])["cluster"].nunique())

        # Flapping = an alert that recovered within 5 minutes: usually noise, not a real problem.
        duration = alerts["resolved_at"] - alerts["started_at"]
        alerts["flapping"] = duration.notna() & (duration <= WINDOW)
        alerts["target_name"] = alerts["target_name"].fillna("(deleted)")
        alerts["key"] = keys.astype(str)
        by_target = (
            alerts.groupby("key")
            .agg(
                name=("target_name", "first"),
                kind=("server_id", lambda s: "server" if s.notna().any() else "application"),
                alerts=("id", "size"),
                flapping=("flapping", "sum"),
                incidents=("incident_id", "nunique"),
            )
            .sort_values(["alerts", "name"], ascending=[False, True])
            .head(TOP_NOISY)
        )
        top = [
            {
                "name": row.name,
                "kind": row.kind,
                "alerts": int(row.alerts),
                "share_percent": round(row.alerts * 100 / raw, 1),
                "flapping_alerts": int(row.flapping),
                "incidents": int(row.incidents),
            }
            for row in by_target.itertuples()
        ]

    return {
        "from": start,
        "to": end,
        "raw_alerts": raw,
        "alerts_in_incidents": linked,
        "incidents": len(incidents),
        "compression_ratio": compression_ratio(linked, len(incidents)),
        "noise_reduction_percent": (
            round((1 - len(incidents) / linked) * 100, 1) if linked and incidents else None
        ),
        "alert_groups": groups,
        "group_compression_ratio": compression_ratio(raw, groups),
        "resolved_incidents": len(resolve_seconds),
        "mean_time_to_resolve_seconds": (
            round(sum(resolve_seconds) / len(resolve_seconds)) if resolve_seconds else None
        ),
        "top_noisy_services": top,
    }
