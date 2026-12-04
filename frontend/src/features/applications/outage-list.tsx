import { Siren } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { formatDuration, timeAgo } from "@/lib/format";
import type { Outage } from "@/types/monitoring";

// Periods when checks failed several times in a row. Each one opened an incident.
export function OutageList({ outages, showMonitor = false }: { outages: Outage[]; showMonitor?: boolean }) {
  if (outages.length === 0) {
    return <EmptyState icon={Siren} title="No downtime" description="Every check passed in this period." className="py-6" />;
  }
  return (
    <ul className="-my-1 divide-y">
      {outages.map((o) => (
        <li key={o.id} className="flex items-start justify-between gap-4 py-3 first:pt-1 last:pb-1">
          <div className="min-w-0">
            <p className="text-sm">
              {showMonitor && <span className="font-medium">{o.monitor_name}: </span>}
              {o.cause}
            </p>
            <p className="text-muted-foreground mt-0.5 text-xs" suppressHydrationWarning>
              Started {timeAgo(o.started_at)} · incident opened after 3 failed checks
            </p>
          </div>
          {o.ongoing ? (
            <span className="text-bad shrink-0 text-xs font-medium">Ongoing</span>
          ) : (
            <span className="text-muted-foreground shrink-0 text-xs tabular-nums">{formatDuration(o.duration_minutes)}</span>
          )}
        </li>
      ))}
    </ul>
  );
}
