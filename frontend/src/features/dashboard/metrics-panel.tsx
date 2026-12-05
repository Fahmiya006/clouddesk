"use client";

import { useState } from "react";
import { MetricChart, type ChartSeries } from "@/components/charts/metric-chart";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TimeRangeToggle, rangeText } from "@/components/common/time-range-toggle";
import { useLiveMetrics } from "@/lib/live/use-live-metrics";
import type { MetricPoint, TimeRange } from "@/types/monitoring";


const cpu: ChartSeries[] = [
  { key: "cpuAvg", label: "Average", color: "var(--chart-1)" },
  { key: "cpuPeak", label: "Peak", color: "var(--chart-2)" },
];
const memory: ChartSeries[] = [{ key: "memory", label: "Used", color: "var(--chart-3)" }];
const network: ChartSeries[] = [
  { key: "netIn", label: "Inbound", color: "var(--chart-1)" },
  { key: "netOut", label: "Outbound", color: "var(--chart-4)" },
];


// CPU, memory and network charts with a shared time-range switch.
export function MetricsPanel({
  metrics,
  sidePanel,
}: {
  metrics: Record<TimeRange, MetricPoint[]>;
  sidePanel: React.ReactNode; // shown next to the network chart on wide screens
}) {
  const [range, setRange] = useState<TimeRange>("24h");
  const live = useLiveMetrics(metrics); // new agent reports appear without a reload
  const data = live.metrics[range];

  return (
    <div className="space-y-4">
      <div className="flex items-center justify-between gap-3">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          Resource usage
          {live.receiving && range !== "7d" && (
            <span className="text-ok inline-flex items-center gap-1 text-[11px] font-medium" title="Updating as agents report">
              <span className="bg-ok size-1.5 animate-pulse rounded-full" /> streaming
            </span>
          )}
        </h2>
        <TimeRangeToggle value={range} onChange={setRange} />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>CPU usage</CardTitle>
            <CardDescription>All servers, {rangeText[range]}</CardDescription>
          </CardHeader>
          <CardContent>
            <MetricChart data={data} series={cpu} unit="%" yMax={100} />
          </CardContent>
        </Card>
        <Card>
          <CardHeader>
            <CardTitle>Memory usage</CardTitle>
            <CardDescription>All servers, {rangeText[range]}</CardDescription>
          </CardHeader>
          <CardContent>
            <MetricChart data={data} series={memory} unit="%" yMax={100} />
          </CardContent>
        </Card>
      </div>

      <div className="grid gap-4 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle>Network traffic</CardTitle>
            <CardDescription>Megabits per second, {rangeText[range]}</CardDescription>
          </CardHeader>
          <CardContent>
            <MetricChart data={data} series={network} unit=" Mbps" height={250} />
          </CardContent>
        </Card>
        {sidePanel}
      </div>
    </div>
  );
}
