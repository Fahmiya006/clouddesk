import { demoAlerts2, demoIncidentRecords } from "@/data/demo/alerts";
import { demoMetrics } from "@/data/demo/metrics";
import { demoMonitors } from "@/data/demo/monitors";
import { demoServers, demoUptimePercent } from "@/data/demo/servers";
import { serverHealth } from "@/lib/health";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { DashboardData } from "@/types/monitoring";

// The ONLY place the dashboard gets its data from.
// NEXT_PUBLIC_USE_API=true -> real backend (see ./live.ts), otherwise demo data.
// The pages and components don't change either way.

const DEMO_DELAY_MS = 600; // pretend network time, so you can see the loading state

export async function getDashboardData(): Promise<DashboardData> {
  if (USE_API) return live.dashboard();
  await new Promise((r) => setTimeout(r, DEMO_DELAY_MS));

  const count = (h: string) => demoServers.filter((s) => serverHealth(s) === h).length;

  return {
    summary: {
      totalServers: demoServers.length,
      healthy: count("healthy"),
      warning: count("warning"),
      critical: count("critical"),
      uptimePercent: demoUptimePercent,
      regions: new Set(demoServers.map((s) => s.region)).size,
    },
    metrics: demoMetrics,
    incidents: demoIncidentRecords,
    alerts: demoAlerts2.slice(0, 5),
    applications: demoMonitors,
  };
}
