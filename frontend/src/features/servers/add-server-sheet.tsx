"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Check, Copy, Plus, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api/errors";
import { createServer } from "@/services/actions";
import type { Billing } from "@/types/monitoring";

// The command that starts the agent from this repository's agent/ folder.
function agentCommand(apiUrl: string, key: string) {
  return `cd agent
CLOUDDESK_API_URL=${apiUrl} \\
CLOUDDESK_AGENT_KEY=${key} \\
.venv/bin/python -m clouddesk_agent`;
}

// "Add server": registers the server (POST /servers), then shows its agent key ONCE
// together with the command to start the agent. When the org's plan is full it
// shows an upgrade prompt instead (the API refuses with 402 plan_limit_reached).
export function AddServerSheet({ billing }: { billing?: Billing }) {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string>();
  const [saving, setSaving] = useState(false);
  const [created, setCreated] = useState<{ name: string; agentKey: string }>();
  const [copied, setCopied] = useState(false);
  const [limitMessage, setLimitMessage] = useState<string>();
  const full = billing ? billing.usage.servers >= billing.usage.max_servers : false;
  const showUpgrade = !created && (full || !!limitMessage);

  const apiUrl = typeof window === "undefined" ? "http://localhost:8000" : window.location.origin;
  const command = created ? agentCommand(apiUrl, created.agentKey) : "";

  function reset() {
    setName("");
    setError(undefined);
    setCreated(undefined);
    setCopied(false);
    setLimitMessage(undefined);
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!name.trim()) return setError("Give the server a name.");
    setSaving(true);
    setError(undefined);
    try {
      const s = await createServer(name.trim());
      setCreated({ name: s.name, agentKey: s.agentKey });
      router.refresh(); // the new server shows up in the list behind the sheet
    } catch (err) {
      if (err instanceof ApiError && err.code === "plan_limit_reached") {
        setLimitMessage(err.message);
        return;
      }
      const f = err instanceof ApiError ? err.fields : {};
      setError(f.name ?? (err instanceof Error ? err.message : "Could not add the server."));
    } finally {
      setSaving(false);
    }
  }

  const copy = async () => {
    await navigator.clipboard?.writeText(command).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <Sheet open={open} onOpenChange={(o) => { setOpen(o); if (!o) reset(); }}>
      <SheetTrigger asChild>
        <Button size="sm">
          <Plus /> Add server
        </Button>
      </SheetTrigger>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        <div className="border-b p-6">
          <SheetTitle>Add a server</SheetTitle>
          <SheetDescription className="mt-1">
            Install the CloudDesk agent. It sends CPU, memory, disk and network data every 30 seconds.
          </SheetDescription>
        </div>
        {showUpgrade ? (
          <div className="space-y-4 p-6 text-sm">
            <div className="border-warn/40 bg-warn/10 rounded-lg border p-4">
              <p className="font-medium">Your plan is full</p>
              <p className="text-muted-foreground mt-1">
                {limitMessage ??
                  `Your ${billing?.plan.name} plan includes up to ${billing?.usage.max_servers} servers and you are using ${billing?.usage.servers}. Upgrade your plan to add more.`}
              </p>
            </div>
            <Button asChild>
              <Link href="/settings#plan" onClick={() => setOpen(false)}>
                <Sparkles /> See plans and upgrade
              </Link>
            </Button>
            <p className="text-muted-foreground text-xs">Or remove a server you no longer need to free up a slot.</p>
          </div>
        ) : !created ? (
          <form onSubmit={submit} className="space-y-4 p-6 text-sm" noValidate>
            <div className="space-y-1.5">
              <label htmlFor="server-name" className="font-medium">Server name</label>
              <Input
                id="server-name"
                value={name}
                onChange={(e) => setName(e.target.value)}
                placeholder="web-01"
                aria-invalid={!!error}
                autoComplete="off"
              />
              {error && <p className="text-destructive text-xs">{error}</p>}
            </div>
            <Button type="submit" disabled={saving}>{saving ? "Creating…" : "Create server and agent key"}</Button>
          </form>
        ) : (
          <ol className="space-y-6 p-6 text-sm">
            <li>
              <p className="font-medium">1. Copy the agent key for {created.name}</p>
              <p className="text-muted-foreground mt-1">
                This is the only time it is shown. If you lose it, rotate the key from the API.
              </p>
            </li>
            <li>
              <p className="font-medium">2. Start the agent</p>
              <div className="bg-background relative mt-2 rounded-md border">
                <pre className="overflow-x-auto p-3 pr-10 font-mono text-xs leading-relaxed">{command}</pre>
                <Button variant="ghost" size="icon-sm" className="absolute top-1.5 right-1.5" onClick={copy} aria-label="Copy command">
                  {copied ? <Check className="text-ok" /> : <Copy />}
                </Button>
              </div>
              <p className="text-muted-foreground mt-2">
                On a Linux server, use the systemd setup in agent/README.md instead.
              </p>
            </li>
            <li>
              <p className="font-medium">3. Wait about a minute</p>
              <p className="text-muted-foreground mt-1">The server turns healthy once the agent sends its first data.</p>
            </li>
          </ol>
        )}
      </SheetContent>
    </Sheet>
  );
}
