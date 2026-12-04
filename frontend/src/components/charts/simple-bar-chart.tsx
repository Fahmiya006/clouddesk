"use client";

import dynamic from "next/dynamic";
import { Skeleton } from "@/components/ui/skeleton";

// Loaded on demand, like MetricChart, to keep other pages small.
export const SimpleBarChart = dynamic(() => import("./simple-bar-chart-impl").then((m) => m.SimpleBarChart), {
  ssr: false,
  loading: () => <Skeleton className="h-[220px] w-full rounded-lg" />,
});
