"use client";

import { useState } from "react";
import { DropdownMenu } from "radix-ui";
import { Building2, Check, ChevronsUpDown, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { apiFetch, resetSessionCache } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import { cn } from "@/lib/utils";
import { resetSession, useSession } from "@/hooks/use-session";

const ONE_YEAR = 60 * 60 * 24 * 365;

// The chosen organization is a UI preference only. The API never trusts it: every
// request names the org in its URL and the API checks the caller's membership of that
// org (from the login token) on every call. A tampered cookie just falls back to the
// first org the user really belongs to.
function chooseOrg(id: string) {
  const secure = window.location.protocol === "https:" ? "; secure" : "";
  document.cookie = `cd_org=${encodeURIComponent(id)}; path=/; max-age=${ONE_YEAR}; samesite=lax${secure}`;
  resetSessionCache();
  resetSession();
  // Detail pages (/servers/<id>) belong to the old org: go to the section's list page.
  const section = window.location.pathname.split("/")[1] || "dashboard";
  // A full reload on purpose: every cached view and the live event stream switch org.
  // eslint-disable-next-line @next/next/no-location-assign-relative-destination
  window.location.assign(`/${section}`);
}

const roleTone: Record<string, string> = {
  owner: "bg-primary/15 text-primary",
  admin: "bg-chart-2/15 text-chart-2",
  member: "bg-secondary text-secondary-foreground",
  viewer: "bg-muted text-muted-foreground",
};

export function OrgSwitcher({ className }: { className?: string }) {
  const session = useSession();
  const [creating, setCreating] = useState(false);
  if (!session) return <div className={cn("bg-muted h-8 w-40 animate-pulse rounded-md", className)} />;

  return (
    <>
      <DropdownMenu.Root>
        <DropdownMenu.Trigger asChild>
          <button
            type="button"
            className={cn(
              "hover:bg-accent focus-visible:ring-ring flex h-9 max-w-[16rem] items-center gap-2 rounded-md border px-2.5 text-sm outline-none focus-visible:ring-2",
              className,
            )}
            aria-label={`Organization: ${session.orgName}. Switch organization`}
          >
            <Building2 className="text-muted-foreground size-4 shrink-0" />
            <span className="truncate font-medium">{session.orgName || "No organization"}</span>
            {session.role && (
              <span className={cn("hidden rounded px-1.5 py-0.5 text-[10px] font-medium uppercase sm:inline", roleTone[session.role])}>
                {session.role}
              </span>
            )}
            <ChevronsUpDown className="text-muted-foreground size-3.5 shrink-0" />
          </button>
        </DropdownMenu.Trigger>
        <DropdownMenu.Portal>
          <DropdownMenu.Content
            align="start"
            sideOffset={6}
            className="bg-popover text-popover-foreground z-50 min-w-64 rounded-lg border p-1 shadow-lg"
          >
            <DropdownMenu.Label className="text-muted-foreground px-2 py-1.5 text-xs">Organizations</DropdownMenu.Label>
            {session.orgs.map((o) => (
              <DropdownMenu.Item
                key={o.id}
                onSelect={() => o.id !== session.orgId && chooseOrg(o.id)}
                className="data-[highlighted]:bg-accent flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm outline-none"
              >
                <Check className={cn("size-4", o.id === session.orgId ? "opacity-100" : "opacity-0")} />
                <span className="min-w-0 flex-1 truncate">{o.name}</span>
                <span className={cn("rounded px-1.5 py-0.5 text-[10px] font-medium uppercase", roleTone[o.role])}>{o.role}</span>
              </DropdownMenu.Item>
            ))}
            <DropdownMenu.Separator className="bg-border my-1 h-px" />
            <DropdownMenu.Item
              onSelect={() => setCreating(true)}
              className="data-[highlighted]:bg-accent flex cursor-pointer items-center gap-2 rounded-md px-2 py-1.5 text-sm outline-none"
            >
              <Plus className="size-4" /> New organization
            </DropdownMenu.Item>
          </DropdownMenu.Content>
        </DropdownMenu.Portal>
      </DropdownMenu.Root>
      <CreateOrgSheet open={creating} onOpenChange={setCreating} />
    </>
  );
}

function CreateOrgSheet({ open, onOpenChange }: { open: boolean; onOpenChange: (v: boolean) => void }) {
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!USE_API) return setError("Creating organizations needs the real backend (demo mode).");
    setBusy(true);
    setError(null);
    try {
      const org = await apiFetch<{ id: string }>("/orgs", { method: "POST", json: { name: name.trim() } });
      chooseOrg(org.id);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not create the organization.");
      setBusy(false);
    }
  }

  return (
    <Sheet open={open} onOpenChange={onOpenChange}>
      <SheetContent className="w-full sm:max-w-md">
        <SheetTitle className="px-6 pt-6">New organization</SheetTitle>
        <SheetDescription className="px-6">
          A separate workspace with its own servers, monitors, alerts and team. You will be its owner.
        </SheetDescription>
        <form onSubmit={submit} className="space-y-4 p-6">
          <label className="block space-y-1.5 text-sm">
            <span className="font-medium">Name</span>
            <Input value={name} onChange={(e) => setName(e.target.value)} placeholder="Acme Production" maxLength={100} required autoFocus />
          </label>
          {error && <p className="text-bad text-sm">{error}</p>}
          <Button type="submit" disabled={busy || !name.trim()}>
            {busy ? "Creating…" : "Create and switch"}
          </Button>
        </form>
      </SheetContent>
    </Sheet>
  );
}
