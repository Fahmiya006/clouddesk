"use client";

import { useState } from "react";
import Link from "next/link";
import { ArrowLeft, Bell, CheckCircle2, Eye, MessageSquare, Send, Siren } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDuration, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { acknowledgeIncident, resolveIncident } from "@/services/actions";
import type { AlertEvent, IncidentRecord, IncidentTimelineEvent } from "@/types/monitoring";
import { AlertSeverityBadge, IncidentStateBadge, RuleStateBadge } from "../alerts/badges";

const icons = { opened: Siren, alert_added: Bell, acknowledged: Eye, comment: MessageSquare, resolved: CheckCircle2, notified: Send };
const tones = {
  opened: "bg-bad/12 text-bad",
  alert_added: "bg-warn/12 text-warn",
  acknowledged: "bg-warn/12 text-warn",
  comment: "bg-secondary text-muted-foreground",
  resolved: "bg-ok/12 text-ok",
  notified: "bg-secondary text-muted-foreground",
};
const titles = { opened: "Incident opened", alert_added: "Alert added", acknowledged: "Acknowledged", comment: "Comment", resolved: "Resolved", notified: "Team notified" };

// Acknowledge / resolve. Live mode calls POST /incidents/{id}/acknowledge and /resolve {note};
// the timeline gets the new entry straight away (the server records the same event).
export function IncidentDetail({ incident: initial, alerts: rawAlerts, events: initialEvents, triggerAlertId = null }: { incident: IncidentRecord; alerts: AlertEvent[]; events: IncidentTimelineEvent[]; triggerAlertId?: string | null }) {
  // Oldest first, so the trigger alert (probable root cause) leads the list.
  const alerts = [...rawAlerts].sort((a, b) => a.started_at.localeCompare(b.started_at));
  const grouped = new Set(alerts.map((a) => a.target_name)).size > 1;
  const [incident, setIncident] = useState(initial);
  const [events, setEvents] = useState(initialEvents);
  const [note, setNote] = useState("");
  const [resolving, setResolving] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  function add(type: IncidentTimelineEvent["type"], body: string | null, at: string) {
    setEvents((e) => [...e, { id: e.length + 10_000, type, actor_user_id: "me", actor_name: "You", alert_id: null, body, created_at: at }]);
  }
  async function run(fn: () => Promise<Partial<IncidentRecord>>, type: "acknowledged" | "resolved", body: string | null) {
    setBusy(true);
    setError(null);
    try {
      const patch = await fn();
      setIncident((i) => ({ ...i, ...patch, target_name: i.target_name }));
      add(type, body, (type === "resolved" ? patch.resolved_at : patch.acknowledged_at) ?? new Date().toISOString());
      return true;
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
      return false;
    } finally {
      setBusy(false);
    }
  }
  const acknowledge = () => run(() => acknowledgeIncident(incident.id), "acknowledged", null);
  async function resolve() {
    const text = note.trim();
    if (await run(() => resolveIncident(incident.id, text), "resolved", text || null)) {
      setResolving(false);
      setNote("");
    }
  }

  const lasted = incident.resolved_at
    ? Math.round((new Date(incident.resolved_at).getTime() - new Date(incident.created_at).getTime()) / 60000)
    : null;
  const targetHref = incident.server_id ? `/servers/${incident.server_id}` : `/applications/${incident.monitor_id}`;

  return (
    <>
      <Link href="/incidents" className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1.5 text-sm">
        <ArrowLeft className="size-4" /> Incidents
      </Link>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <p className="text-muted-foreground font-mono text-xs">#{incident.number}</p>
          <h1 className="mt-1 text-xl font-semibold tracking-tight sm:text-2xl">{incident.title}</h1>
          <div className="mt-2 flex flex-wrap items-center gap-3">
            <IncidentStateBadge status={incident.status} />
            <AlertSeverityBadge severity={incident.severity} />
            <span className="text-muted-foreground text-xs" suppressHydrationWarning>
              {lasted !== null ? `Lasted ${formatDuration(lasted)}` : `Opened ${timeAgo(incident.created_at)}`}
            </span>
          </div>
        </div>
        {incident.status !== "resolved" && (
          <div className="flex gap-2">
            {incident.status === "open" && (
              <Button variant="outline" size="sm" onClick={acknowledge} disabled={busy}><Eye /> Acknowledge</Button>
            )}
            <Button size="sm" onClick={() => setResolving(true)}><CheckCircle2 /> Resolve</Button>
          </div>
        )}
      </div>

      {error && <p className="text-bad mb-4 text-sm" role="alert">{error}</p>}

      {resolving && (
        <Card className="mb-4">
          <CardContent className="space-y-3">
            <label htmlFor="note" className="text-sm font-medium">What fixed it? (optional)</label>
            <textarea
              id="note"
              value={note}
              maxLength={2000}
              onChange={(e) => setNote(e.target.value)}
              rows={3}
              className="border-input focus-visible:border-ring focus-visible:ring-ring/50 w-full rounded-md border bg-transparent px-3 py-2 text-sm outline-none focus-visible:ring-[3px]"
              placeholder="Restarted the worker and cleared the job queue."
            />
            <div className="flex justify-end gap-2">
              <Button variant="ghost" size="sm" onClick={() => setResolving(false)}>Cancel</Button>
              <Button size="sm" onClick={resolve} disabled={busy}>Mark resolved</Button>
            </div>
          </CardContent>
        </Card>
      )}

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader><CardTitle>Timeline</CardTitle></CardHeader>
          <CardContent>
            <ol className="before:bg-border relative space-y-5 before:absolute before:top-2 before:bottom-2 before:left-[15px] before:w-px">
              {events.map((e) => {
                const Icon = icons[e.type];
                return (
                  <li key={e.id} className="relative flex gap-3">
                    <span className={cn("ring-card relative grid size-8 shrink-0 place-items-center rounded-full ring-4", tones[e.type])}>
                      <Icon className="size-3.5" />
                    </span>
                    <div className="pt-1">
                      <p className="text-sm">
                        <span className="font-medium">{titles[e.type]}</span>
                        {e.actor_name && <span className="text-muted-foreground"> by {e.actor_name}</span>}
                      </p>
                      {e.body && <p className="text-muted-foreground mt-0.5 text-sm">{e.body}</p>}
                      <p className="text-muted-foreground mt-0.5 text-xs" suppressHydrationWarning>{timeAgo(e.created_at)}</p>
                    </div>
                  </li>
                );
              })}
            </ol>
          </CardContent>
        </Card>

        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Affected</CardTitle></CardHeader>
            <CardContent className="text-sm">
              <Link href={targetHref} className="text-primary hover:underline">{incident.target_name}</Link>
              <p className="text-muted-foreground mt-1 text-xs">{incident.server_id ? "Server" : "Application"}</p>
            </CardContent>
          </Card>
          <Card>
            <CardHeader>
              <CardTitle>Alerts ({alerts.length})</CardTitle>
              {alerts.length > 1 && (
                <p className="text-muted-foreground text-xs">
                  {grouped ? "Related alerts on several targets were grouped into this incident." : "Later alerts on the same target joined this incident."}
                </p>
              )}
            </CardHeader>
            <CardContent>
              <ul className="-my-1 divide-y">
                {alerts.map((a) => (
                  <li key={a.id} className="py-3 first:pt-1 last:pb-1">
                    <div className="flex items-start justify-between gap-2">
                      <p className="text-sm">{a.message}</p>
                      {a.status === "firing" ? <RuleStateBadge state="firing" /> : <span className="text-muted-foreground text-xs">Resolved</span>}
                    </div>
                    <p className="text-muted-foreground mt-0.5 text-xs">Rule: {a.rule_name}</p>
                    {a.id === triggerAlertId && alerts.length > 1 && (
                      <span className="bg-bad/12 text-bad mt-1.5 inline-block rounded px-1.5 py-0.5 text-xs font-medium">Trigger · probable root cause</span>
                    )}
                  </li>
                ))}
              </ul>
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
