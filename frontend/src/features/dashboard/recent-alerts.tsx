"use client";

import { useState } from "react";
import { BellOff } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AlertSeverityBadge } from "@/features/alerts/badges";
import { timeAgo } from "@/lib/format";
import { useLiveEvents } from "@/lib/live/live-provider";
import type { AlertEvent } from "@/types/monitoring";

// Shows new and resolved alerts the moment the API pushes them (no reload).
export function RecentAlerts({ alerts: initial }: { alerts: AlertEvent[] }) {
  const [pushed, setPushed] = useState<AlertEvent[]>([]);
  useLiveEvents((e) => {
    if (e.type !== "alert") return;
    const alert: AlertEvent = {
      id: e.alert_id, rule_id: e.rule_id, incident_id: e.incident_id, status: e.status, severity: e.severity,
      triggered_value: e.value, message: e.message, started_at: e.started_at, resolved_at: e.resolved_at,
      rule_name: e.rule_name, target_name: "",
    };
    setPushed((prev) => [alert, ...prev.filter((a) => a.id !== alert.id)].slice(0, 5));
  });
  const pushedIds = new Set(pushed.map((a) => a.id));
  const alerts = [...pushed, ...initial.filter((a) => !pushedIds.has(a.id))].slice(0, 5);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Recent alerts</CardTitle>
        <CardDescription>Latest triggered rules</CardDescription>
      </CardHeader>
      <CardContent>
        {alerts.length === 0 ? (
          <EmptyState icon={BellOff} title="No alerts" description="Nothing has fired recently." />
        ) : (
          <ul className="-my-1 divide-y">
            {alerts.map((a) => (
              <li key={a.id} className="flex items-start gap-3 py-3 first:pt-1 last:pb-1">
                <div className="min-w-0 flex-1">
                  <p className="text-sm">{a.message}</p>
                  <p className="text-muted-foreground mt-0.5 truncate text-xs" suppressHydrationWarning>
                    {a.status === "firing" ? <span className="text-bad">Firing</span> : "Resolved"} · {timeAgo(a.started_at)}
                  </p>
                </div>
                <AlertSeverityBadge severity={a.severity} />
              </li>
            ))}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
