import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ApplicationActions } from "@/features/applications/application-actions";
import { ChecksTable } from "@/features/applications/checks-table";
import { formatPct, uptimeTone } from "@/features/applications/monitor-status";
import { OutageList } from "@/features/applications/outage-list";
import { ResponseTimeChart } from "@/features/applications/response-time-chart";
import { UptimeBars } from "@/features/applications/uptime-bars";
import { getMonitor } from "@/services/monitors";

export default async function ApplicationDetailsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const detail = await getMonitor(id);
  if (!detail) notFound();
  const { monitor: m, responseTimes, daily, checks, outages } = detail;
  const days90 = daily.filter((d) => d.uptime_percent !== null);
  const uptime90 = days90.length ? days90.reduce((a, d) => a + (d.uptime_percent ?? 0), 0) / days90.length : null;

  const settings: [string, string][] = [
    ["Method", m.method],
    ["Interval", m.interval_seconds < 3600 ? `Every ${m.interval_seconds / 60} min` : "Every 30 min"],
    ["Timeout", `${m.timeout_seconds} s`],
    ["Expected status", m.expected_status_codes.length ? m.expected_status_codes.join(", ") : "Any 2xx or 3xx"],
  ];

  return (
    <>
      <Link href="/applications" className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1.5 text-sm">
        <ArrowLeft className="size-4" /> Applications
      </Link>

      <div className="mb-6 flex flex-col gap-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{m.name}</h1>
          <a href={m.url} target="_blank" rel="noopener noreferrer" className="text-muted-foreground hover:text-foreground mt-1 block truncate font-mono text-sm">
            {m.url}
          </a>
        </div>
        <ApplicationActions monitor={m} />
      </div>

      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {([["Last 24 hours", m.uptime["24h"]], ["Last 7 days", m.uptime["7d"]], ["Last 30 days", m.uptime["30d"]], ["Last 90 days", uptime90 === null ? null : Math.round(uptime90 * 100) / 100]] as const).map(([label, v]) => (
          <div key={label} className="bg-card rounded-xl border p-4 sm:p-5">
            <p className="text-muted-foreground text-xs font-medium sm:text-sm">Uptime · {label}</p>
            <p className={`mt-3 text-2xl font-semibold tabular-nums sm:text-3xl ${uptimeTone(v)}`}>{formatPct(v)}</p>
          </div>
        ))}
      </div>

      <Card className="mt-4">
        <CardHeader>
          <CardTitle>Uptime history</CardTitle>
          <CardDescription>Last 90 days. Hover a day for details.</CardDescription>
        </CardHeader>
        <CardContent>
          <UptimeBars days={daily} />
          <div className="text-muted-foreground mt-2 flex justify-between text-xs">
            <span>90 days ago</span>
            <span>Today</span>
          </div>
        </CardContent>
      </Card>

      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <ResponseTimeChart data={responseTimes} />
        </div>
        <div className="space-y-4">
          <Card>
            <CardHeader><CardTitle>Downtime and incidents</CardTitle></CardHeader>
            <CardContent><OutageList outages={outages} /></CardContent>
          </Card>
          <Card>
            <CardHeader><CardTitle>Check settings</CardTitle></CardHeader>
            <CardContent>
              <dl className="divide-y text-sm">
                {settings.map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4 py-2 first:pt-0 last:pb-0">
                    <dt className="text-muted-foreground">{k}</dt>
                    <dd>{v}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>
        </div>
      </div>

      <Card className="mt-4 pb-4">
        <CardHeader>
          <CardTitle>Recent checks</CardTitle>
          <CardDescription>Every HTTP check with its status code and response time.</CardDescription>
        </CardHeader>
        <CardContent className="px-0">
          <ChecksTable checks={checks} />
        </CardContent>
      </Card>
    </>
  );
}
