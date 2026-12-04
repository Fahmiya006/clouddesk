"use client";

import { useMemo, useState } from "react";
import { Clock, Cpu, Download, MemoryStick, Printer, ShieldCheck, Siren } from "lucide-react";
import { MetricChart, type ChartSeries } from "@/components/charts/metric-chart";
import { SimpleBarChart } from "@/components/charts/simple-bar-chart";
import { EmptyState } from "@/components/common/empty-state";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { AlertSeverityBadge } from "@/features/alerts/badges";
import { formatPct, uptimeTone } from "@/features/applications/monitor-status";
import { downloadCsv } from "@/lib/csv";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";
import type { AnalyticsData } from "@/types/monitoring";
import { NoiseReductionCard } from "./noise-reduction-card";
import { PredictiveInsightsCard } from "./predictive-insights-card";
import { useAnalytics } from "./use-analytics";

type Period = "7" | "30" | "90" | "custom";

const shift = (date: string, days: number) => {
  const d = new Date(date + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() - days);
  return d.toISOString().slice(0, 10);
};

const charts: { title: string; unit: string; yMax?: number; series: ChartSeries[] }[] = [
  { title: "CPU trend", unit: "%", yMax: 100, series: [{ key: "cpuAvg", label: "Daily average", color: "var(--chart-1)" }, { key: "cpuPeak", label: "Peak", color: "var(--chart-2)" }] },
  { title: "Memory trend", unit: "%", yMax: 100, series: [{ key: "memory", label: "Daily average", color: "var(--chart-3)" }] },
  { title: "Disk trend", unit: "%", yMax: 100, series: [{ key: "disk", label: "Daily average", color: "var(--warn)" }] },
  { title: "Network trend", unit: " Mbps", series: [{ key: "netIn", label: "Inbound", color: "var(--chart-1)" }, { key: "netOut", label: "Outbound", color: "var(--chart-4)" }] },
];

export function AnalyticsView({ data }: { data: AnalyticsData }) {
  // Latest day with data, or the server's "today" for a new account with no data yet.
  const today = useMemo(() => data.serverDaily.reduce((max, r) => (r.date > max ? r.date : max), data.asOf), [data]);
  const earliest = shift(today, 89);
  const [period, setPeriod] = useState<Period>("30");
  const [custom, setCustom] = useState({ from: shift(today, 13), to: today });
  const [serverId, setServerId] = useState("all");

  const from = period === "custom" ? custom.from : shift(today, Number(period) - 1);
  const to = period === "custom" ? custom.to : today;
  const rangeError = period === "custom" && (custom.from > custom.to ? "Start date must be before end date." : null);

  const a = useAnalytics(data, { from, to, serverId });
  const serverLabel = serverId === "all" ? "all servers" : data.servers.find((s) => s.id === serverId)?.name;

  function exportCsv() {
    const rows = a.infra.map((d) => ({
      date: d.date,
      scope: serverLabel ?? "",
      cpu_avg_percent: d.cpuAvg,
      cpu_peak_percent: d.cpuPeak,
      memory_avg_percent: d.memory,
      disk_avg_percent: d.disk,
      net_in_mbps: d.netIn,
      net_out_mbps: d.netOut,
      app_response_avg_ms: a.response.find((r) => r.time === d.time)?.avg_ms ?? null,
      incidents_opened: a.incidents.filter((i) => i.opened_at.slice(0, 10) === d.date).length,
    }));
    downloadCsv(`clouddesk-report_${from}_to_${to}.csv`, rows);
  }

  const maxSeverity = Math.max(1, ...a.bySeverity.map((s) => s.count));

  return (
    <>
      <PageHeader
        title="Analytics"
        description={`Performance report for ${serverLabel}, ${from} to ${to}.`}
        actions={
          <>
            <Button variant="outline" size="sm" onClick={() => window.print()} className="print:hidden">
              <Printer /> Print / PDF
            </Button>
            <Button size="sm" onClick={exportCsv} disabled={!a.infra.length} className="print:hidden">
              <Download /> Export CSV
            </Button>
          </>
        }
      />

      <PredictiveInsightsCard />

      {/* Filters */}
      <div className="bg-card mb-4 flex flex-col gap-3 rounded-xl border p-4 sm:flex-row sm:flex-wrap sm:items-end print:hidden">
        <div className="space-y-1.5">
          <label htmlFor="period" className="text-muted-foreground text-xs font-medium">Period</label>
          <Select value={period} onValueChange={(v) => setPeriod(v as Period)}>
            <SelectTrigger id="period" size="sm" className="w-full sm:w-44"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="7">Last 7 days</SelectItem>
              <SelectItem value="30">Last 30 days</SelectItem>
              <SelectItem value="90">Last 90 days</SelectItem>
              <SelectItem value="custom">Custom dates</SelectItem>
            </SelectContent>
          </Select>
        </div>
        {period === "custom" && (
          <div className="flex gap-2">
            <div className="space-y-1.5">
              <label htmlFor="from" className="text-muted-foreground text-xs font-medium">From</label>
              <Input id="from" type="date" className="h-8 [color-scheme:dark]" min={earliest} max={today} value={custom.from} onChange={(e) => setCustom((c) => ({ ...c, from: e.target.value }))} />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="to" className="text-muted-foreground text-xs font-medium">To</label>
              <Input id="to" type="date" className="h-8 [color-scheme:dark]" min={earliest} max={today} value={custom.to} onChange={(e) => setCustom((c) => ({ ...c, to: e.target.value }))} />
            </div>
          </div>
        )}
        <div className="space-y-1.5">
          <label htmlFor="server" className="text-muted-foreground text-xs font-medium">Server</label>
          <Select value={serverId} onValueChange={setServerId}>
            <SelectTrigger id="server" size="sm" className="w-full sm:w-48"><SelectValue /></SelectTrigger>
            <SelectContent>
              <SelectItem value="all">All servers</SelectItem>
              {data.servers.map((s) => <SelectItem key={s.id} value={s.id}>{s.name}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
        {rangeError && <p className="text-bad text-xs sm:pb-2">{rangeError}</p>}
        <p className="text-muted-foreground text-xs sm:ml-auto sm:pb-2">Data is kept for 90 days.</p>
      </div>

      {a.infra.length === 0 ? (
        <Card><EmptyState title="No data for these filters" description="Pick a different period or server." className="py-16" /></Card>
      ) : (
        <>
          <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-5">
            <StatCard label="Avg CPU" value={`${a.summary.cpu}%`} icon={Cpu} tone="brand" />
            <StatCard label="Avg memory" value={`${a.summary.memory}%`} icon={MemoryStick} tone="brand" />
            <StatCard label="App uptime" value={formatPct(a.summary.uptime)} icon={ShieldCheck} tone="ok" />
            <StatCard label="Incidents" value={a.summary.incidents} icon={Siren} tone="warn" />
            <StatCard label="Mean time to resolve" value={a.summary.mttr ? formatDuration(a.summary.mttr) : "–"} icon={Clock} className="col-span-2 lg:col-span-1" />
          </div>

          <h2 className="mt-8 mb-3 text-sm font-semibold">Infrastructure</h2>
          <div className="grid gap-4 lg:grid-cols-2">
            {charts.map((c) => (
              <Card key={c.title} className="break-inside-avoid">
                <CardHeader>
                  <CardTitle>{c.title}</CardTitle>
                  <CardDescription>{serverLabel}, per day</CardDescription>
                </CardHeader>
                <CardContent>
                  <MetricChart data={a.infra} series={c.series} unit={c.unit} yMax={c.yMax} height={200} />
                </CardContent>
              </Card>
            ))}
          </div>

          <h2 className="mt-8 mb-3 text-sm font-semibold">Applications</h2>
          <div className="grid gap-4 xl:grid-cols-5">
            <Card className="xl:col-span-2">
              <CardHeader>
                <CardTitle>Response time</CardTitle>
                <CardDescription>Average of all applications, per day</CardDescription>
              </CardHeader>
              <CardContent>
                <MetricChart data={a.response} series={[{ key: "avg_ms", label: "Average", color: "var(--chart-1)" }]} unit=" ms" height={230} />
              </CardContent>
            </Card>
            <Card className="pb-2 xl:col-span-3">
              <CardHeader>
                <CardTitle>Uptime report</CardTitle>
                <CardDescription>Availability and speed per application</CardDescription>
              </CardHeader>
              <CardContent className="px-0">
                <Table>
                  <TableHeader>
                    <TableRow className="hover:bg-transparent">
                      <TableHead className="pl-5">Application</TableHead>
                      <TableHead className="text-right">Uptime</TableHead>
                      <TableHead className="text-right">Downtime</TableHead>
                      <TableHead className="text-right">Avg</TableHead>
                      <TableHead className="pr-5 text-right">p95</TableHead>
                    </TableRow>
                  </TableHeader>
                  <TableBody>
                    {a.uptime.map((u) => (
                      <TableRow key={u.id}>
                        <TableCell className="pl-5 font-medium">{u.name}</TableCell>
                        <TableCell className={cn("text-right tabular-nums", uptimeTone(u.uptime))}>{formatPct(u.uptime)}</TableCell>
                        <TableCell className="text-muted-foreground text-right tabular-nums">{u.downtime ? formatDuration(u.downtime) : "–"}</TableCell>
                        <TableCell className="text-right tabular-nums">{u.avgMs === null ? "–" : `${u.avgMs} ms`}</TableCell>
                        <TableCell className="pr-5 text-right tabular-nums">{u.p95Ms === null ? "–" : `${u.p95Ms} ms`}</TableCell>
                      </TableRow>
                    ))}
                  </TableBody>
                </Table>
              </CardContent>
            </Card>
          </div>

          <h2 className="mt-8 mb-3 text-sm font-semibold">Incidents</h2>
          <div className="grid gap-4 lg:grid-cols-3">
            <Card className="lg:col-span-2">
              <CardHeader>
                <CardTitle>Incidents per week</CardTitle>
                <CardDescription>{a.summary.incidents} in this period</CardDescription>
              </CardHeader>
              <CardContent>
                <SimpleBarChart data={a.perWeek} dataKey="incidents" name="Incidents" color="var(--chart-2)" />
              </CardContent>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle>By severity</CardTitle>
                <CardDescription>Mean time to resolve: {a.summary.mttr ? formatDuration(a.summary.mttr) : "–"}</CardDescription>
              </CardHeader>
              <CardContent>
                <ul className="space-y-4">
                  {a.bySeverity.map((s) => (
                    <li key={s.severity} className="flex items-center gap-3">
                      <div className="w-20"><AlertSeverityBadge severity={s.severity} /></div>
                      <div className="bg-secondary h-2 flex-1 overflow-hidden rounded-full">
                        <div className="bg-primary h-full rounded-full" style={{ width: `${(s.count / maxSeverity) * 100}%` }} />
                      </div>
                      <span className="w-6 text-right text-sm tabular-nums">{s.count}</span>
                    </li>
                  ))}
                </ul>
              </CardContent>
            </Card>
          </div>
        </>
      )}

      {!rangeError && (
        <>
          <h2 className="mt-8 mb-3 text-sm font-semibold">Alert noise</h2>
          <NoiseReductionCard from={from} to={to} />
        </>
      )}
    </>
  );
}
