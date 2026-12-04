import { CRITICAL_AT, WARN_AT } from "@/lib/health";
import { cn } from "@/lib/utils";

// A thin percentage bar that turns amber at 75% and red at 90%.
export function UsageBar({
  value,
  className,
  barClassName = "w-16",
  showLabel = true,
}: {
  value: number;
  className?: string;
  barClassName?: string; // e.g. "flex-1" to stretch the bar
  showLabel?: boolean;
}) {
  const color = value >= CRITICAL_AT ? "bg-bad" : value >= WARN_AT ? "bg-warn" : "bg-primary";
  return (
    <div className={cn("flex items-center gap-2", className)}>
      <div className={cn("bg-secondary h-1.5 overflow-hidden rounded-full", barClassName)} role="meter" aria-valuenow={value} aria-valuemin={0} aria-valuemax={100}>
        <div className={cn("h-full rounded-full", color)} style={{ width: `${Math.min(100, value)}%` }} />
      </div>
      {showLabel && <span className="w-9 text-xs tabular-nums">{Math.round(value)}%</span>}
    </div>
  );
}
