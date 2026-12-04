import { BellOff } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AlertSeverityBadge } from "@/features/alerts/badges";
import { timeAgo } from "@/lib/format";
import type { AlertEvent } from "@/types/monitoring";

export function RecentAlerts({ alerts }: { alerts: AlertEvent[] }) {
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
