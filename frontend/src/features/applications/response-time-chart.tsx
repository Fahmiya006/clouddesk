"use client";

import { useState } from "react";
import { MetricChart, type ChartSeries } from "@/components/charts/metric-chart";
import { TimeRangeToggle, rangeText } from "@/components/common/time-range-toggle";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { ResponseTimePoint, TimeRange } from "@/types/monitoring";

const series: ChartSeries[] = [
  { key: "avg_ms", label: "Average", color: "var(--chart-1)" },
  { key: "p95_ms", label: "95th percentile", color: "var(--chart-2)" },
];

export function ResponseTimeChart({ data }: { data: Record<TimeRange, ResponseTimePoint[]> }) {
  const [range, setRange] = useState<TimeRange>("24h");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Response time</CardTitle>
        <CardDescription>Milliseconds, {rangeText[range]}</CardDescription>
        <CardAction><TimeRangeToggle value={range} onChange={setRange} /></CardAction>
      </CardHeader>
      <CardContent>
        <MetricChart data={data[range]} series={series} unit=" ms" height={240} />
      </CardContent>
    </Card>
  );
}
