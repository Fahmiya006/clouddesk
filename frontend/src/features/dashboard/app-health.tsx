import Link from "next/link";
import { ArrowUpRight } from "lucide-react";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { MonitorStatusBadge, formatPct, uptimeTone } from "@/features/applications/monitor-status";
import { cn } from "@/lib/utils";
import type { Monitor } from "@/types/monitoring";

const order = { down: 0, pending: 1, up: 2, paused: 3 };

// Compact tiles: one per application, problems first.
export function AppHealth({ applications }: { applications: Monitor[] }) {
  const sorted = [...applications].sort((a, b) => order[a.current_status] - order[b.current_status]);
  const up = applications.filter((a) => a.current_status === "up").length;
  const active = applications.filter((a) => a.is_active).length;

  return (
    <Card className="mt-4">
      <CardHeader>
        <CardTitle>Application health</CardTitle>
        <CardDescription>{up} of {active} active applications up</CardDescription>
        <CardAction>
          <Link href="/uptime" className="text-muted-foreground hover:text-foreground flex items-center gap-1 text-xs">
            Uptime <ArrowUpRight className="size-3.5" />
          </Link>
        </CardAction>
      </CardHeader>
      <CardContent>
        <ul className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {sorted.map((m) => (
            <li key={m.id}>
              <Link
                href={`/applications/${m.id}`}
                className={cn(
                  "hover:bg-secondary/60 block rounded-lg border p-3 transition-colors",
                  m.current_status === "down" && "border-bad/40 bg-bad/5",
                )}
              >
                <div className="flex items-center justify-between gap-2">
                  <p className="truncate text-sm font-medium">{m.name}</p>
                  <MonitorStatusBadge status={m.current_status} />
                </div>
                <div className="text-muted-foreground mt-2 flex justify-between text-xs">
                  <span>
                    24h <span className={cn("tabular-nums", uptimeTone(m.uptime["24h"]))}>{formatPct(m.uptime["24h"])}</span>
                  </span>
                  <span className="tabular-nums">{m.last_response_ms === null ? "–" : `${m.last_response_ms} ms`}</span>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </CardContent>
    </Card>
  );
}
