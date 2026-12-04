"use client";

import { cn } from "@/lib/utils";
import type { TimeRange } from "@/types/monitoring";

const ranges: TimeRange[] = ["1h", "24h", "7d"];

export const rangeText: Record<TimeRange, string> = {
  "1h": "last hour",
  "24h": "last 24 hours",
  "7d": "last 7 days",
};

// Segmented 1h / 24h / 7d switch used above charts.
export function TimeRangeToggle({ value, onChange }: { value: TimeRange; onChange: (r: TimeRange) => void }) {
  return (
    <div role="group" aria-label="Time range" className="bg-card inline-flex rounded-md border p-0.5">
      {ranges.map((r) => (
        <button
          key={r}
          type="button"
          onClick={() => onChange(r)}
          aria-pressed={value === r}
          className={cn(
            "rounded px-3 py-1 text-xs font-medium transition-colors",
            value === r ? "bg-secondary text-foreground" : "text-muted-foreground hover:text-foreground",
          )}
        >
          {r}
        </button>
      ))}
    </div>
  );
}
