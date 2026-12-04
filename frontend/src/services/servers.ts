import { demoServerMetrics } from "@/data/demo/metrics";
import { demoServerEvents, demoServers, demoVolumes } from "@/data/demo/servers";
import { serverHealth } from "@/lib/health";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { Server, ServerDetail } from "@/types/monitoring";

// Data access for servers. Swap the bodies for real API calls later:
//   GET /api/v1/orgs/{org_id}/servers
//   GET /api/v1/orgs/{org_id}/servers/{id}  (+ /metrics?range=…)
const delay = (ms = 500) => new Promise((r) => setTimeout(r, ms));

export async function getServers(): Promise<Server[]> {
  if (USE_API) return live.servers();
  await delay();
  return demoServers;
}

export async function getServer(id: string): Promise<ServerDetail | null> {
  if (USE_API) return live.server(id);
  await delay();
  const server = demoServers.find((s) => s.id === id);
  if (!server) return null;
  const l = server.latest;
  return {
    server,
    health: serverHealth(server),
    metrics: demoServerMetrics(l?.cpu_percent ?? 0, l?.memory_percent ?? 0, l?.disk_percent ?? 0),
    volumes: demoVolumes(server),
    events: demoServerEvents(server),
  };
}
