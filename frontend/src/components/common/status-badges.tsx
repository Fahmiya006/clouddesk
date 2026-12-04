import { cn } from "@/lib/utils";

const healthStyles = {
  healthy: { text: "Healthy", className: "text-ok" },
  warning: { text: "Warning", className: "text-warn" },
  critical: { text: "Critical", className: "text-bad" },
  offline: { text: "Offline", className: "text-muted-foreground" },
} as const;

export function HealthBadge({ health }: { health: keyof typeof healthStyles }) {
  const h = healthStyles[health];
  return (
    <span className={cn("inline-flex items-center gap-1.5 text-xs font-medium", h.className)}>
      <span className="relative flex size-2">
        {health === "critical" && <span className="absolute inline-flex size-full animate-ping rounded-full bg-current opacity-60" />}
        <span className="relative inline-flex size-2 rounded-full bg-current" />
      </span>
      {h.text}
    </span>
  );
}
