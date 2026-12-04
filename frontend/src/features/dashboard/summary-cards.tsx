import { AlertTriangle, CheckCircle2, Gauge, Server, XCircle } from "lucide-react";
import { StatCard } from "@/components/common/stat-card";
import type { DashboardSummary } from "@/types/monitoring";

export function SummaryCards({ summary: s }: { summary: DashboardSummary }) {
  const pct = s.totalServers ? Math.round((s.healthy / s.totalServers) * 100) : 0;
  return (
    // 2 per row on phones, 3 on tablets, 5 on wide screens
    <div className="grid grid-cols-2 gap-3 sm:gap-4 md:grid-cols-3 xl:grid-cols-5">
      <StatCard label="Total servers" value={s.totalServers} hint={s.regions ? `Across ${s.regions} regions` : s.offline ? `${s.offline} offline` : "All reporting"} icon={Server} tone="brand" />
      <StatCard label="Healthy" value={s.healthy} hint={`${pct}% of fleet`} icon={CheckCircle2} tone="ok" />
      <StatCard label="Warning" value={s.warning} hint="CPU, memory or disk over 75%" icon={AlertTriangle} tone="warn" />
      <StatCard label="Critical" value={s.critical} hint="Needs attention now" icon={XCircle} tone="bad" />
      <StatCard
        label="Overall uptime"
        value={`${s.uptimePercent}%`}
        hint={s.uptimeLabel ?? "Last 30 days"}
        icon={Gauge}
        className="col-span-2 md:col-span-1"
      />
    </div>
  );
}
