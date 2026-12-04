import {
  demoChecks, demoDailyUptime, demoMonitors, demoOutages, demoResponseTimes,
} from "@/data/demo/monitors";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { Monitor, MonitorDetail, Outage } from "@/types/monitoring";

// Data access for applications (the backend calls them "monitors").
// Real endpoints, when connected:
//   GET  /api/v1/orgs/{org_id}/monitors
//   POST /api/v1/orgs/{org_id}/monitors            (backend re-checks the URL for SSRF)
//   GET  /api/v1/orgs/{org_id}/monitors/{id}       (+ /results, /response-times?range=)
//   POST /api/v1/orgs/{org_id}/monitors/{id}/pause | /resume | /check-now
const delay = (ms = 500) => new Promise((r) => setTimeout(r, ms));

export async function getMonitors(): Promise<Monitor[]> {
  if (USE_API) return live.monitors();
  await delay();
  return demoMonitors;
}

export async function getMonitor(id: string): Promise<MonitorDetail | null> {
  if (USE_API) return live.monitor(id);
  await delay();
  const monitor = demoMonitors.find((m) => m.id === id);
  if (!monitor) return null;
  return {
    monitor,
    responseTimes: demoResponseTimes(id),
    daily: demoDailyUptime(id),
    checks: demoChecks(id),
    outages: demoOutages().filter((o) => o.monitor_id === id),
  };
}

export async function getOutages(): Promise<Outage[]> {
  if (USE_API) return (await live.uptimeOverview()).outages;
  await delay();
  return demoOutages();
}

export async function getUptimeOverview() {
  if (USE_API) return live.uptimeOverview();
  await delay();
  const outages = demoOutages();
  const monthAgo = Date.now() - 30 * 86_400_000;
  return {
    monitors: demoMonitors,
    daily: Object.fromEntries(demoMonitors.map((m) => [m.id, demoDailyUptime(m.id)])),
    outages,
    outagesLast30: outages.filter((o) => new Date(o.started_at).getTime() > monthAgo),
  };
}
