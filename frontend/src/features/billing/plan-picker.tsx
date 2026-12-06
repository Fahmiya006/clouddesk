"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Loader2 } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { formatPrice } from "@/lib/plans";
import { cn } from "@/lib/utils";
import { changePlan } from "@/services/actions";
import type { Billing, PlanId, Role } from "@/types/monitoring";

// The plan cards in Settings. Owners can switch plan while self-serve is on;
// everyone else sees who to ask.
export function PlanPicker({ billing: initial, myRole }: { billing: Billing; myRole: Role }) {
  const router = useRouter();
  const [billing, setBilling] = useState(initial);
  const [busy, setBusy] = useState<PlanId | null>(null);
  const [error, setError] = useState<string | null>(null);
  const isOwner = myRole === "owner";
  const current = billing.plan;
  const used = billing.usage.servers;

  async function choose(id: PlanId) {
    setBusy(id);
    setError(null);
    try {
      const next = await changePlan(id);
      const plan = billing.plans.find((p) => p.id === id)!;
      setBilling(next ?? { ...billing, plan, usage: { ...billing.usage, max_servers: plan.max_servers } });
      router.refresh(); // limits shown elsewhere update too
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not change the plan.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <div className="space-y-3">
      <p className="text-sm">
        You&apos;re on the <span className="font-medium">{current.name}</span> plan, using{" "}
        <span className="tabular-nums">{used} of {billing.usage.max_servers}</span> servers.
      </p>
      <div className="grid gap-3 sm:grid-cols-3">
        {billing.plans.map((p) => {
          const isCurrent = p.id === current.id;
          const tooSmall = used > p.max_servers;
          const upgrade = p.max_servers > current.max_servers;
          return (
            <div
              key={p.id}
              className={cn("flex flex-col rounded-lg border p-4", isCurrent && "border-primary bg-primary/5")}
            >
              <div className="flex items-center justify-between gap-2">
                <p className="font-medium">{p.name}</p>
                {isCurrent && <Badge variant="secondary">Current</Badge>}
              </div>
              <p className="mt-2">
                <span className="text-2xl font-semibold tabular-nums">{formatPrice(p)}</span>
                <span className="text-muted-foreground text-xs"> / month</span>
              </p>
              <p className="mt-1 text-sm">Up to {p.max_servers} servers</p>
              <p className="text-muted-foreground mt-1 text-xs">{p.description}</p>
              <div className="mt-auto pt-4">
                {isCurrent ? (
                  <p className="text-muted-foreground flex items-center gap-1 text-xs"><Check className="size-3.5" /> Your plan</p>
                ) : billing.can_change_plan && isOwner ? (
                  <Button
                    type="button"
                    size="sm"
                    variant={upgrade ? "default" : "outline"}
                    className="w-full"
                    disabled={busy !== null || tooSmall}
                    title={tooSmall ? `Remove servers first: this plan allows ${p.max_servers}.` : undefined}
                    onClick={() => choose(p.id)}
                  >
                    {busy === p.id && <Loader2 className="animate-spin" />}
                    {upgrade ? `Upgrade to ${p.name}` : `Switch to ${p.name}`}
                  </Button>
                ) : null}
              </div>
            </div>
          );
        })}
      </div>
      {error && <p className="text-bad text-xs">{error}</p>}
      {!billing.can_change_plan ? (
        <p className="text-muted-foreground text-xs">
          To change plan,{" "}
          {billing.contact_email ? (
            <a className="text-foreground underline" href={`mailto:${billing.contact_email}?subject=CloudDesk%20plan%20upgrade`}>
              email {billing.contact_email}
            </a>
          ) : (
            "contact the CloudDesk team"
          )}
          . Online payment is coming soon.
        </p>
      ) : !isOwner ? (
        <p className="text-muted-foreground text-xs">Only the organization owner can change the plan.</p>
      ) : (
        <p className="text-muted-foreground text-xs">
          Payments aren&apos;t connected yet, so plan changes take effect straight away without a charge.
        </p>
      )}
    </div>
  );
}
