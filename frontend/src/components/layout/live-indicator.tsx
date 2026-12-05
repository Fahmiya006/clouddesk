"use client";

import { useLive } from "@/lib/live/live-provider";
import { cn } from "@/lib/utils";

const TEXT = { live: "Live", demo: "Live demo", connecting: "Connecting…", reconnecting: "Reconnecting…", offline: "Offline" } as const;

// Pulsing badge in the top bar: is this tab receiving real-time updates?
export function LiveIndicator({ className }: { className?: string }) {
  const { status, transport } = useLive();
  const on = status === "live" || status === "demo";
  const title = on
    ? `Real-time updates are on${transport ? ` (${transport === "redis" ? "Redis Pub/Sub" : transport === "memory" ? "in-memory" : "simulated"})` : ""}`
    : status === "offline"
      ? "Real-time updates are off. Data refreshes when you reload."
      : "Connecting to real-time updates…";
  return (
    <span
      role="status"
      aria-live="polite"
      title={title}
      className={cn(
        "inline-flex items-center gap-2 rounded-full border px-2.5 py-1 text-xs font-medium",
        on ? "border-ok/30 text-ok" : status === "offline" ? "text-muted-foreground" : "border-warn/30 text-warn",
        className,
      )}
    >
      <span className="relative flex size-2">
        {on && <span className="bg-ok absolute inline-flex size-full animate-ping rounded-full opacity-75 motion-reduce:hidden" />}
        <span className={cn("relative inline-flex size-2 rounded-full", on ? "bg-ok" : status === "offline" ? "bg-muted-foreground" : "bg-warn")} />
      </span>
      {TEXT[status]}
    </span>
  );
}
