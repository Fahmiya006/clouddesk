import { useMemo } from "react";
import type { AlertSeverity, AnalyticsData } from "@/types/monitoring";

export type Filters = { from: string; to: string; serverId: string };

const avg = (xs: number[]) => (xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0);
const r1 = (n: number) => Math.round(n * 10) / 10;
const shortDate = (d: string) => new Date(d + "T00:00:00").toLocaleDateString("en-GB", { day: "numeric", month: "short" });

// Works out every number and series the Analytics page shows, for the chosen filters.
// (With the real API, most of this moves to the database query.)
export function useAnalytics(data: AnalyticsData, f: Filters) {
  return useMemo(() => {
    const inRange = (d: string) => d >= f.from && d <= f.to;
    const rows = data.serverDaily.filter((r) => inRange(r.date) && (f.serverId === "all" || r.server_id === f.serverId));

    // One point per day, averaged across the selected servers
    const byDate = new Map<string, typeof rows>();
    for (const r of rows) byDate.set(r.date, [...(byDate.get(r.date) ?? []), r]);
    const dates = [...byDate.keys()].sort();
    const infra = dates.map((date) => {
      const day = byDate.get(date)!;
      return {
        date,
        time: shortDate(date),
        cpuAvg: r1(avg(day.map((d) => d.cpu_avg))),
        cpuPeak: r1(avg(day.map((d) => d.cpu_p95))),
        memory: r1(avg(day.map((d) => d.memory_avg))),
        disk: r1(avg(day.map((d) => d.disk_avg))),
        // network is a total across servers, not an average
        netIn: r1(day.reduce((a, d) => a + d.net_in_mbps, 0)),
        netOut: r1(day.reduce((a, d) => a + d.net_out_mbps, 0)),
      };
    });

    const appRows = data.appDaily.filter((r) => inRange(r.date));
    const response = dates.map((date) => ({
      time: shortDate(date),
      avg_ms: Math.round(avg(appRows.filter((r) => r.date === date).map((r) => r.avg_ms))),
    }));

    const uptime = data.monitors.map((m) => {
      const days = (data.uptimeDaily[m.id] ?? []).filter((d) => inRange(d.date) && d.uptime_percent !== null);
      const ms = appRows.filter((r) => r.monitor_id === m.id).map((r) => r.avg_ms).sort((a, b) => a - b);
      return {
        id: m.id,
        name: m.name,
        uptime: days.length ? Math.round(avg(days.map((d) => d.uptime_percent!)) * 100) / 100 : null,
        downtime: days.reduce((a, d) => a + d.downtime_minutes, 0),
        avgMs: ms.length ? Math.round(avg(ms)) : null,
        p95Ms: ms.length ? ms[Math.floor(ms.length * 0.95)] ?? ms[ms.length - 1] : null,
      };
    });

    const serverName = data.servers.find((s) => s.id === f.serverId)?.name;
    const incidents = data.incidents.filter((i) => {
      const d = i.opened_at.slice(0, 10);
      return inRange(d) && (f.serverId === "all" || i.source === serverName);
    });
    const bySeverity = (["critical", "warning", "info"] as AlertSeverity[]).map((s) => ({
      severity: s,
      count: incidents.filter((i) => i.severity === s).length,
    }));
    const resolved = incidents.filter((i) => i.minutes_to_resolve !== null);
    const mttr = Math.round(avg(resolved.map((i) => i.minutes_to_resolve!)));

    // Incidents per week (weeks start on the "from" date)
    const start = new Date(f.from + "T00:00:00").getTime();
    const days = (new Date(f.to + "T00:00:00").getTime() - start) / 86_400_000 + 1;
    const weeks = Math.max(1, Math.ceil(days / 7));
    const perWeek = Array.from({ length: weeks }, (_, w) => ({
      label: shortDate(new Date(start + w * 7 * 86_400_000).toISOString().slice(0, 10)),
      incidents: incidents.filter((i) => Math.floor((new Date(i.opened_at).getTime() - start) / (7 * 86_400_000)) === w).length,
    }));

    return {
      infra,
      response,
      uptime,
      incidents,
      bySeverity,
      perWeek,
      summary: {
        cpu: r1(avg(infra.map((d) => d.cpuAvg))),
        memory: r1(avg(infra.map((d) => d.memory))),
        uptime: (() => {
          const u = uptime.map((x) => x.uptime).filter((x): x is number => x !== null);
          return u.length ? Math.round(avg(u) * 100) / 100 : null;
        })(),
        incidents: incidents.length,
        mttr,
      },
    };
  }, [data, f.from, f.to, f.serverId]);
}
