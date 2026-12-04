import Link from "next/link";
import { AlertTriangle, CheckCircle2, Clock, Siren } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { MonitorStatusBadge, formatPct, uptimeTone } from "@/features/applications/monitor-status";
import { OutageList } from "@/features/applications/outage-list";
import { UptimeBars } from "@/features/applications/uptime-bars";
import { formatDuration } from "@/lib/format";
import { getUptimeOverview } from "@/services/monitors";

export default async function UptimePage() {
  const { monitors, daily, outages, outagesLast30: last30 } = await getUptimeOverview();
  const active = monitors.filter((m) => m.is_active);
  const down = active.filter((m) => m.current_status === "down");
  const known = active.map((m) => m.uptime["30d"]).filter((v): v is number => v != null);
  const avg30 = known.length ? known.reduce((a, v) => a + v, 0) / known.length : 100;
  const downMinutes = last30.reduce((a, o) => a + o.duration_minutes, 0);

  return (
    <>
      <PageHeader title="Uptime" description="Availability of every application over the last 90 days." />

      <div
        className={`mb-4 flex items-center gap-3 rounded-xl border p-4 ${down.length ? "border-bad/30 bg-bad/8" : "border-ok/30 bg-ok/8"}`}
        role="status"
      >
        {down.length ? <AlertTriangle className="text-bad size-5 shrink-0" /> : <CheckCircle2 className="text-ok size-5 shrink-0" />}
        <p className="text-sm font-medium">
          {down.length
            ? `${down.length} application${down.length > 1 ? "s are" : " is"} down: ${down.map((m) => m.name).join(", ")}`
            : "All applications are up"}
        </p>
      </div>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Average uptime (30d)" value={`${avg30.toFixed(2)}%`} icon={CheckCircle2} tone="ok" />
        <StatCard label="Applications down" value={down.length} icon={AlertTriangle} tone={down.length ? "bad" : "neutral"} />
        <StatCard label="Downtime events (30d)" value={last30.length} icon={Siren} tone="warn" />
        <StatCard label="Total downtime (30d)" value={formatDuration(downMinutes)} icon={Clock} />
      </div>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Card className="xl:col-span-2">
          <CardHeader>
            <CardTitle>Uptime history</CardTitle>
            <CardDescription>Each bar is one day. Green is 99.9% or better, amber 99%, red below.</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-6">
              {monitors.map((m) => (
                <li key={m.id}>
                  <div className="mb-2 flex items-center justify-between gap-3">
                    <div className="flex min-w-0 items-center gap-3">
                      <Link href={`/applications/${m.id}`} className="truncate text-sm font-medium hover:underline">{m.name}</Link>
                      <MonitorStatusBadge status={m.current_status} />
                    </div>
                    <span className={`shrink-0 text-sm tabular-nums ${uptimeTone(m.uptime["30d"])}`}>{formatPct(m.uptime["30d"])}</span>
                  </div>
                  <UptimeBars days={daily[m.id]} className="h-7" />
                </li>
              ))}
            </ul>
            <div className="text-muted-foreground mt-3 flex justify-between text-xs">
              <span>90 days ago</span>
              <span>Today</span>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Recent downtime</CardTitle>
            <CardDescription>3 failed checks in a row open an incident.</CardDescription>
          </CardHeader>
          <CardContent>
            <OutageList outages={outages.slice(0, 8)} showMonitor />
          </CardContent>
        </Card>
      </div>
    </>
  );
}
