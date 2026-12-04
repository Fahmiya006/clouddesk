import type { AlertEvent, AlertRule, IncidentRecord, IncidentTimelineEvent } from "@/types/monitoring";

const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

type R = [id: string, name: string, type: "server" | "monitor", targetId: string, target: string, metric: AlertRule["metric"],
  threshold: number | null, severity: AlertRule["severity"], state: AlertRule["state"], last: number | null, enabled?: boolean, mutedMin?: number];

const rules: R[] = [
  ["rul-01", "CPU above 90%", "server", "srv-07", "worker-01", "cpu_percent", 90, "critical", "firing", 97],
  ["rul-02", "CPU above 80%", "server", "srv-04", "web-prod-02", "cpu_percent", 80, "warning", "firing", 81],
  ["rul-03", "Memory above 85%", "server", "srv-10", "queue-01", "memory_percent", 85, "warning", "firing", 85.4],
  ["rul-04", "Disk above 80%", "server", "srv-05", "db-primary", "disk_percent", 80, "warning", "pending", 78],
  ["rul-05", "Server offline", "server", "srv-01", "api-prod-01", "server_offline", null, "critical", "ok", 0],
  ["rul-06", "Webhooks down", "monitor", "mon-07", "Customer webhooks", "status_down", null, "critical", "firing", 1],
  ["rul-07", "Public API slow", "monitor", "mon-03", "Public API", "response_time_ms", 800, "warning", "ok", 410],
  ["rul-08", "Checkout API down", "monitor", "mon-04", "Checkout API", "status_down", null, "critical", "ok", 0],
  ["rul-09", "Staging CPU above 90%", "server", "srv-12", "staging-01", "cpu_percent", 90, "info", "ok", 9, true, 60 * 20],
  ["rul-10", "Blog down", "monitor", "mon-08", "Blog", "status_down", null, "warning", "ok", null, false],
];

export const demoRules: AlertRule[] = rules.map(([id, name, type, targetId, target, metric, threshold, severity, state, last, enabled = true, mutedMin]) => ({
  id, name,
  target_type: type,
  monitor_id: type === "monitor" ? targetId : null,
  server_id: type === "server" ? targetId : null,
  metric,
  operator: "gt",
  threshold,
  aggregation: "avg",
  window_seconds: 300,
  for_seconds: metric === "status_down" ? 0 : 300,
  severity,
  is_enabled: enabled,
  muted_until: mutedMin ? ago(-mutedMin) : null,
  state,
  state_changed_at: state === "ok" ? ago(60 * 30) : ago(state === "pending" ? 3 : 12),
  last_evaluated_at: ago(0.5),
  last_value: last,
  created_at: ago(60 * 24 * 60),
  updated_at: ago(60 * 24 * 2),
  target_name: target,
}));

const ruleById = Object.fromEntries(demoRules.map((r) => [r.id, r]));

type A = [id: string, rule: string, status: AlertEvent["status"], value: number | null, msg: string, startMin: number, durMin: number | null, inc: string | null];
const alerts: A[] = [
  ["alt-120", "rul-06", "firing", 1, "Customer webhooks is down: connection timed out after 10s", 7, null, "inc-42"],
  ["alt-119", "rul-01", "firing", 97, "worker-01 CPU at 97% (avg over 5 min)", 12, null, "inc-41"],
  ["alt-118", "rul-02", "firing", 81, "web-prod-02 CPU at 81% (avg over 5 min)", 21, null, null],
  ["alt-117", "rul-03", "firing", 85.4, "queue-01 memory at 85.4%", 37, null, "inc-40"],
  ["alt-116", "rul-07", "resolved", 1240, "Public API response time 1240 ms", 64, 48, "inc-39"],
  ["alt-115", "rul-08", "resolved", 1, "Checkout API is down: HTTP 500", 60 * 77, 9, "inc-38"],
  ["alt-114", "rul-05", "resolved", 1, "api-prod-01 stopped reporting for 3 minutes", 60 * 30, 6, null],
  ["alt-113", "rul-04", "resolved", 82, "db-primary disk at 82%", 60 * 52, 180, "inc-37"],
  ["alt-112", "rul-01", "resolved", 93, "worker-01 CPU at 93% (avg over 5 min)", 60 * 96, 22, "inc-36"],
  ["alt-111", "rul-06", "resolved", 1, "Customer webhooks is down: HTTP 504", 60 * 24 * 19, 18, "inc-35"],
  ["alt-110", "rul-02", "resolved", 84, "web-prod-02 CPU at 84% (avg over 5 min)", 60 * 24 * 6, 14, null],
  ["alt-109", "rul-03", "resolved", 88, "queue-01 memory at 88%", 60 * 24 * 9, 41, null],
];

export const demoAlerts2: AlertEvent[] = alerts.map(([id, rule, status, value, message, start, dur, inc]) => ({
  id, rule_id: rule, incident_id: inc, status,
  severity: ruleById[rule].severity,
  triggered_value: value, message,
  started_at: ago(start),
  resolved_at: dur === null ? null : ago(start - dur),
  rule_name: ruleById[rule].name,
  target_name: ruleById[rule].target_name,
}));

type I = [id: string, n: number, title: string, status: IncidentRecord["status"], sev: IncidentRecord["severity"], target: string, kind: "server" | "monitor", targetId: string, openMin: number, ackMin: number | null, resMin: number | null];
const incidents: I[] = [
  ["inc-42", 42, "Customer webhooks is down", "open", "critical", "Customer webhooks", "monitor", "mon-07", 7, null, null],
  ["inc-41", 41, "worker-01 CPU saturated", "acknowledged", "critical", "worker-01", "server", "srv-07", 12, 9, null],
  ["inc-40", 40, "queue-01 memory above 85%", "open", "warning", "queue-01", "server", "srv-10", 37, null, null],
  ["inc-39", 39, "Public API slow and returning 503", "resolved", "warning", "Public API", "monitor", "mon-03", 64, 58, 16],
  ["inc-38", 38, "Checkout API is down", "resolved", "critical", "Checkout API", "monitor", "mon-04", 60 * 77, 60 * 77 - 3, 60 * 77 - 9],
  ["inc-37", 37, "db-primary disk almost full", "resolved", "warning", "db-primary", "server", "srv-05", 60 * 52, 60 * 51, 60 * 49],
  ["inc-36", 36, "worker-01 CPU saturated", "resolved", "critical", "worker-01", "server", "srv-07", 60 * 96, 60 * 96 - 4, 60 * 96 - 22],
  ["inc-35", 35, "Customer webhooks is down", "resolved", "critical", "Customer webhooks", "monitor", "mon-07", 60 * 24 * 19, 60 * 24 * 19 - 5, 60 * 24 * 19 - 18],
];

export const demoIncidentRecords: IncidentRecord[] = incidents.map(([id, number, title, status, severity, target, kind, targetId, open, ack, res]) => ({
  id, number, title, status, severity,
  monitor_id: kind === "monitor" ? targetId : null,
  server_id: kind === "server" ? targetId : null,
  acknowledged_by: ack === null ? null : "usr-1",
  acknowledged_at: ack === null ? null : ago(ack),
  resolved_by: res === null ? null : "usr-1",
  resolved_at: res === null ? null : ago(res),
  created_at: ago(open),
  updated_at: ago(res ?? ack ?? open),
  target_name: target,
}));

export function demoIncidentTimeline(inc: IncidentRecord): IncidentTimelineEvent[] {
  const rel = demoAlerts2.filter((a) => a.incident_id === inc.id);
  const ev: IncidentTimelineEvent[] = [
    { id: 1, type: "opened", actor_user_id: null, actor_name: null, alert_id: rel[0]?.id ?? null, body: `Opened by rule "${rel[0]?.rule_name ?? "alert"}"`, created_at: inc.created_at },
    { id: 2, type: "notified", actor_user_id: null, actor_name: null, alert_id: null, body: "Sent to #ops-alerts on Slack and emailed 2 people", created_at: inc.created_at },
  ];
  if (inc.acknowledged_at) ev.push({ id: 3, type: "acknowledged", actor_user_id: "usr-1", actor_name: "Dana Kim", alert_id: null, body: null, created_at: inc.acknowledged_at });
  if (inc.acknowledged_at) ev.push({ id: 4, type: "comment", actor_user_id: "usr-2", actor_name: "Sam Lee", alert_id: null, body: "Looking into it. Restarting the affected service.", created_at: new Date(new Date(inc.acknowledged_at).getTime() + 60_000).toISOString() });
  if (inc.resolved_at) ev.push({ id: 5, type: "resolved", actor_user_id: "usr-1", actor_name: "Dana Kim", alert_id: null, body: "Back to normal after restart.", created_at: inc.resolved_at });
  return ev;
}

export const demoAlertsForIncident = (id: string) => demoAlerts2.filter((a) => a.incident_id === id);
