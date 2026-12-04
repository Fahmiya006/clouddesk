import { demoAppDaily, demoIncidentHistory, demoServerDaily, demoUptimeDaily } from "@/data/demo/analytics";
import { demoMonitors } from "@/data/demo/monitors";
import { demoServers } from "@/data/demo/servers";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { AnalyticsData } from "@/types/monitoring";

// Demo: returns 90 days of DAILY totals, and the page filters them in the browser.
// With the real backend, the page will send the filters instead, e.g.
//   GET /api/v1/orgs/{org_id}/analytics/servers?from=2026-11-01&to=2026-12-01&server_id=…
// and the database returns pre-aggregated rows (one per day), never raw metrics,
// so reports stay fast even with months of data.
export async function getAnalytics(): Promise<AnalyticsData> {
  if (USE_API) return live.analytics();
  await new Promise((r) => setTimeout(r, 600));
  const serverDaily = demoServerDaily();
  return {
    asOf: serverDaily.reduce((max, r) => (r.date > max ? r.date : max), ""),
    servers: demoServers.map((s) => ({ id: s.id, name: s.name })),
    monitors: demoMonitors.map((m) => ({ id: m.id, name: m.name })),
    serverDaily,
    appDaily: demoAppDaily(),
    uptimeDaily: demoUptimeDaily(),
    incidents: demoIncidentHistory(),
  };
}
