import Link from "next/link";
import { ArrowUpRight, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { Billing } from "@/types/monitoring";

export const atServerLimit = (b: Billing) => b.usage.servers >= b.usage.max_servers;

// "Free plan · 2 of 3 servers" with a bar, and an upgrade button once the
// org is close to (or at) its limit. Shown on the overview and servers pages.
export function PlanUsage({ billing, className }: { billing: Billing; className?: string }) {
  const { servers, max_servers } = billing.usage;
  const pct = max_servers > 0 ? Math.min(100, (servers / max_servers) * 100) : 100;
  const full = servers >= max_servers;
  const nearlyFull = !full && servers >= max_servers - 1;
  const hasBiggerPlan = billing.plans.some((p) => p.max_servers > max_servers);

  return (
    <Card className={cn("py-4", full && "border-warn/50", className)}>
      <CardContent className="flex flex-col gap-3 px-4 sm:flex-row sm:items-center sm:gap-6">
        <div className="min-w-0 flex-1">
          <p className="flex flex-wrap items-baseline gap-x-2 text-sm">
            <span className="font-medium">{billing.plan.name} plan</span>
            <span className="text-muted-foreground tabular-nums">
              {servers} of {max_servers} servers used
            </span>
          </p>
          <div
            className="bg-secondary mt-2 h-1.5 overflow-hidden rounded-full"
            role="meter"
            aria-label="Servers used"
            aria-valuenow={servers}
            aria-valuemin={0}
            aria-valuemax={max_servers}
          >
            <div
              className={cn("h-full rounded-full", full ? "bg-warn" : "bg-primary")}
              style={{ width: `${pct}%` }}
            />
          </div>
          {full && (
            <p className="text-warn mt-2 text-xs">
              You&apos;ve reached your plan&apos;s server limit. Upgrade to add more servers.
            </p>
          )}
        </div>
        {hasBiggerPlan && (full || nearlyFull) && (
          <Button asChild size="sm" variant={full ? "default" : "outline"} className="shrink-0">
            <Link href="/settings#plan">
              <Sparkles /> Upgrade plan
            </Link>
          </Button>
        )}
        {hasBiggerPlan && !full && !nearlyFull && (
          <Link href="/settings#plan" className="text-muted-foreground hover:text-foreground inline-flex shrink-0 items-center gap-1 text-xs">
            See plans <ArrowUpRight className="size-3" />
          </Link>
        )}
      </CardContent>
    </Card>
  );
}
