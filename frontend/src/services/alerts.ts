import { demoAlerts2, demoAlertsForIncident, demoIncidentRecords, demoIncidentTimeline, demoRules } from "@/data/demo/alerts";
import { demoMonitors } from "@/data/demo/monitors";
import { demoServers } from "@/data/demo/servers";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { AlertEvent, AlertRule, IncidentRecord, IncidentTimelineEvent } from "@/types/monitoring";

// Real endpoints when connected:
//   GET /orgs/{org_id}/alert-rules, POST/PATCH/DELETE, POST {id}/mute {until}, POST {id}/unmute
//   GET /orgs/{org_id}/alerts?status=firing|resolved&severity=
//   GET /orgs/{org_id}/incidents?status=open,acknowledged
//   GET /orgs/{org_id}/incidents/{id} (with alerts[]), GET {id}/events
//   POST {id}/acknowledge, POST {id}/resolve {note}
const delay = (ms = 500) => new Promise((r) => setTimeout(r, ms));

type Target = { id: string; name: string };

export async function getAlertsPage(): Promise<{ rules: AlertRule[]; alerts: AlertEvent[]; servers: Target[]; monitors: Target[] }> {
  if (USE_API) return live.alertsPage();
  await delay();
  return {
    rules: demoRules,
    alerts: demoAlerts2,
    // names for the "new rule" form
    servers: demoServers.map((s) => ({ id: s.id, name: s.name })),
    monitors: demoMonitors.map((m) => ({ id: m.id, name: m.name })),
  };
}

export async function getIncidents(): Promise<IncidentRecord[]> {
  if (USE_API) return live.incidents();
  await delay();
  return demoIncidentRecords;
}

// triggerAlertId: the earliest alert of the incident, the probable root cause of a grouped alert storm.
export async function getIncident(id: string): Promise<{ incident: IncidentRecord; alerts: AlertEvent[]; events: IncidentTimelineEvent[]; triggerAlertId: string | null } | null> {
  if (USE_API) return live.incident(id);
  await delay();
  const incident = demoIncidentRecords.find((i) => i.id === id);
  if (!incident) return null;
  const alerts = demoAlertsForIncident(id);
  const trigger = [...alerts].sort((a, b) => a.started_at.localeCompare(b.started_at))[0];
  return { incident, alerts, events: demoIncidentTimeline(incident), triggerAlertId: trigger?.id ?? null };
}
