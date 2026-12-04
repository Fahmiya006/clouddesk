"use client";

import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";

export type { ChartSeries } from "./metric-chart-impl";

// The chart library (Recharts) is large, so it is loaded separately, only on pages
// that draw a chart, after the rest of the page is on screen.
export const MetricChart = dynamic(() => import("./metric-chart-impl").then((m) => m.MetricChart), {
  ssr: false,
  loading: () => <Skeleton className="h-[220px] w-full rounded-lg" />,
}) as typeof import("./metric-chart-impl").MetricChart;
