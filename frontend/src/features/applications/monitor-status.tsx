import { cn } from "@/lib/utils";
import type { MonitorStatus } from "@/types/monitoring";

const styles: Record<MonitorStatus, { text: string; className: string }> = {
  up: { text: "Up", className: "text-ok" },
  down: { text: "Down", className: "text-bad" },
  paused: { text: "Paused", className: "text-muted-foreground" },
  pending: { text: "Pending", className: "text-sky-300" },
};

export function MonitorStatusBadge({ status }: { status: MonitorStatus }) {
  const s = styles[status];
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium", s.className)}>
      <span className="relative flex size-2">
        {status === "down" && <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />}
        <span className="relative inline-flex size-2 rounded-full bg-current" />
      </span>
      {s.text}
    </span>
  );
}

// Colour for an uptime percentage: green ≥ 99.9, amber ≥ 99, red below.
export function uptimeTone(pct: number | null) {
  if (pct === null) return "text-muted-foreground";
  if (pct >= 99.9) return "text-ok";
  if (pct >= 99) return "text-warn";
  return "text-bad";
}

export function formatPct(pct: number | null) {
  if (pct === null) return "–";
  return pct === 100 ? "100%" : `${pct.toFixed(2)}%`;
}
