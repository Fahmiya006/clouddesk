import { seeded } from "@/lib/random";
import type { AlertSeverity, DailyAppResponse, DailyServerMetrics, HistoricIncident } from "@/types/monitoring";
import { demoDailyUptime, demoMonitors } from "./monitors";
import { demoServers } from "./servers";

const DAYS = 90;
const dayStr = (daysAgo: number) => new Date(Date.now() - daysAgo * 86_400_000).toISOString().slice(0, 10);

// 90 days of daily averages per server. Load grows slowly (so trends are visible)
// and dips at weekends.
export function demoServerDaily(): DailyServerMetrics[] {
  return demoServers.flatMap((s) => {
    const r = seeded(s.id + "daily");
    const cpu = s.latest?.cpu_percent ?? 30;
    const mem = s.latest?.memory_percent ?? 50;
    const disk = s.latest?.disk_percent ?? 40;
    return Array.from({ length: DAYS }, (_, i) => {
      const daysAgo = DAYS - 1 - i;
      const growth = 0.82 + (i / DAYS) * 0.18;
      const weekend = [0, 6].includes(new Date(Date.now() - daysAgo * 86_400_000).getDay()) ? 0.8 : 1;
      const cpuAvg = Math.min(99, cpu * growth * weekend * (0.9 + r() * 0.2));
      return {
        date: dayStr(daysAgo),
        server_id: s.id,
        cpu_avg: round(cpuAvg),
        cpu_p95: round(Math.min(100, cpuAvg * (1.25 + r() * 0.2))),
        memory_avg: round(Math.min(99, mem * (0.95 + (i / DAYS) * 0.05) * (0.97 + r() * 0.06))),
        disk_avg: round(Math.min(99, disk - 9 + (i / DAYS) * 9)),
        net_in_mbps: round(((cpu * 3 + 40) * 0.1) * growth * weekend * (0.85 + r() * 0.3)),
        net_out_mbps: round(((cpu * 2 + 25) * 0.1) * growth * weekend * (0.85 + r() * 0.3)),
      };
    });
  });
}

export function demoAppDaily(): DailyAppResponse[] {
  return demoMonitors.flatMap((m) => {
    const r = seeded(m.id + "rt");
    const base = m.last_response_ms ?? 250;
    return Array.from({ length: DAYS }, (_, i) => ({
      date: dayStr(DAYS - 1 - i),
      monitor_id: m.id,
      avg_ms: Math.round(base * (0.85 + r() * 0.3) * (r() < 0.04 ? 1.8 : 1)),
    }));
  });
}

export function demoUptimeDaily() {
  return Object.fromEntries(demoMonitors.map((m) => [m.id, demoDailyUptime(m.id)]));
}

const titles: [string, string][] = [
  ["CPU saturated", "server"], ["Memory above 90%", "server"], ["Disk almost full", "server"],
  ["HTTP 503 from health check", "app"], ["Response time above 2s", "app"], ["TLS handshake failed", "app"],
  ["Agent stopped reporting", "server"], ["Connection timed out", "app"],
];
const severities: AlertSeverity[] = ["critical", "critical", "warning", "warning", "warning", "warning", "info", "info"];

export function demoIncidentHistory(): HistoricIncident[] {
  const r = seeded("incident-history");
  return Array.from({ length: 46 }, (_, i) => {
    const [title, kind] = titles[Math.floor(r() * titles.length)];
    const source = kind === "server"
      ? demoServers[Math.floor(r() * demoServers.length)].name
      : demoMonitors[Math.floor(r() * demoMonitors.length)].name;
    const minutesAgo = Math.round(r() * DAYS * 1440);
    const severity = severities[Math.floor(r() * severities.length)];
    const mttr = Math.round((severity === "critical" ? 20 : severity === "warning" ? 40 : 60) * (0.4 + r() * 1.6));
    const open = minutesAgo < 180 && i % 3 === 0;
    return {
      id: `INC-${900 + i}`,
      title: `${source}: ${title}`,
      severity,
      source,
      opened_at: new Date(Date.now() - minutesAgo * 60_000).toISOString(),
      resolved_at: open ? null : new Date(Date.now() - (minutesAgo - mttr) * 60_000).toISOString(),
      minutes_to_resolve: open ? null : mttr,
    };
  }).sort((a, b) => b.opened_at.localeCompare(a.opened_at));
}

function round(n: number) {
  return Math.round(n * 10) / 10;
}
