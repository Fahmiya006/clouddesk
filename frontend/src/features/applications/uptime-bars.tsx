import { cn } from "@/lib/utils";
import type { DailyUptime } from "@/types/monitoring";

function barColor(pct: number | null) {
  if (pct === null) return "bg-secondary";
  if (pct >= 99.9) return "bg-ok/80";
  if (pct >= 99) return "bg-warn/90";
  return "bg-bad/90";
}

// One thin bar per day (oldest on the left). Hover a bar to see that day's numbers.
export function UptimeBars({ days, className }: { days: DailyUptime[]; className?: string }) {
  return (
    <div className={cn("flex h-8 items-stretch gap-[2px]", className)} role="img" aria-label={`Uptime for the last ${days.length} days`}>
      {days.map((d) => (
        <div
          key={d.date}
          title={
            d.uptime_percent === null
              ? `${d.date}: no data`
              : `${d.date}: ${d.uptime_percent}% up${d.downtime_minutes ? `, ${d.downtime_minutes} min down` : ""}`
          }
          className={cn("min-w-[2px] flex-1 rounded-[2px] transition-opacity hover:opacity-70", barColor(d.uptime_percent))}
        />
      ))}
    </div>
  );
}
