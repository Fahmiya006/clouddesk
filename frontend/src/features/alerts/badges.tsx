import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { AlertRule, AlertSeverity, IncidentState, RuleMetric, RuleOperator } from "@/types/monitoring";

const sev: Record<AlertSeverity, string> = {
  critical: "bg-bad/12 text-bad border-bad/25",
  warning: "bg-warn/12 text-warn border-warn/25",
  info: "bg-sky-400/12 text-sky-300 border-sky-400/25",
};

export function AlertSeverityBadge({ severity }: { severity: AlertSeverity }) {
  return <Badge variant="outline" className={cn("capitalize", sev[severity])}>{severity}</Badge>;
}

const dot = (className: string, text: string, pulse = false) => (
  <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium capitalize", className)}>
    <span className="relative flex size-2">
      {pulse && <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />}
      <span className="relative inline-flex size-2 rounded-full bg-current" />
    </span>
    {text}
  </span>
);

export function RuleStateBadge({ state }: { state: AlertRule["state"] }) {
  if (state === "firing") return dot("text-bad", "Firing", true);
  if (state === "pending") return dot("text-warn", "Pending");
  return dot("text-ok", "OK");
}

export function IncidentStateBadge({ status }: { status: IncidentState }) {
  if (status === "open") return dot("text-bad", "Open", true);
  if (status === "acknowledged") return dot("text-warn", "Acknowledged");
  return dot("text-ok", "Resolved");
}

export const metricLabel: Record<RuleMetric, string> = {
  cpu_percent: "CPU",
  memory_percent: "Memory",
  disk_percent: "Disk",
  server_offline: "Server offline",
  status_down: "App down",
  response_time_ms: "Response time",
};
const opText: Record<RuleOperator, string> = { gt: ">", gte: "≥", lt: "<", lte: "≤" };

// "CPU > 90% for 5 min"
export function ruleCondition(r: Pick<AlertRule, "metric" | "operator" | "threshold" | "window_seconds">) {
  if (r.metric === "server_offline") return "No data for 3 min";
  if (r.metric === "status_down") return "Check fails";
  const unit = r.metric === "response_time_ms" ? " ms" : "%";
  return `${metricLabel[r.metric]} ${opText[r.operator]} ${r.threshold}${unit} (avg ${r.window_seconds / 60} min)`;
}
