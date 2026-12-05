"use client";

import { useState } from "react";
import { MetricChart, type ChartSeries } from "@/components/charts/metric-chart";
import { TimeRangeToggle, rangeText } from "@/components/common/time-range-toggle";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useLiveMetrics } from "@/lib/live/use-live-metrics";
import type { MetricPoint, TimeRange } from "@/types/monitoring";

const charts: { title: string; unit: string; yMax?: number; series: ChartSeries[] }[] = [
  {
    title: "CPU",
    unit: "%",
    yMax: 100,
    series: [
      { key: "cpuAvg", label: "Average", color: "var(--chart-1)" },
      { key: "cpuPeak", label: "Peak", color: "var(--chart-2)" },
    ],
  },
  { title: "Memory", unit: "%", yMax: 100, series: [{ key: "memory", label: "Used", color: "var(--chart-3)" }] },
  { title: "Disk", unit: "%", yMax: 100, series: [{ key: "disk", label: "Used", color: "var(--warn)" }] },
  {
    title: "Network",
    unit: " Mbps",
    series: [
      { key: "netIn", label: "Inbound", color: "var(--chart-1)" },
      { key: "netOut", label: "Outbound", color: "var(--chart-4)" },
    ],
  },
];

export function ServerCharts({ metrics: base, serverId }: { metrics: Record<TimeRange, MetricPoint[]>; serverId?: string }) {
  const [range, setRange] = useState<TimeRange>("24h");
  const { metrics } = useLiveMetrics(base, serverId ?? "none"); // this server's reports, live
  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold">Metrics</h2>
        <TimeRangeToggle value={range} onChange={setRange} />
      </div>
      <div className="grid gap-4 md:grid-cols-2">
        {charts.map((c) => (
          <Card key={c.title}>
            <CardHeader>
              <CardTitle>{c.title}</CardTitle>
              <CardDescription>{rangeText[range]}</CardDescription>
            </CardHeader>
            <CardContent>
              <MetricChart data={metrics[range]} series={c.series} unit={c.unit} yMax={c.yMax} height={190} />
            </CardContent>
          </Card>
        ))}
      </div>
    </div>
  );
}
