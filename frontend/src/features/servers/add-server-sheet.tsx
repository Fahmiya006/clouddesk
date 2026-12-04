"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";
import { Check, Copy, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api/errors";
import { createServer } from "@/services/actions";

// The command that starts the agent from this repository's agent/ folder.
function agentCommand(apiUrl: string, key: string) {
  return `cd agent
CLOUDDESK_API_URL=${apiUrl} \\
CLOUDDESK_AGENT_KEY=${key} \\
.venv/bin/python -m clouddesk_agent`;
}

// "Add server": registers the server (POST /servers), then shows its agent key ONCE
// together with the command to start the agent.
export function AddServerSheet() {
  const router = useRouter();
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [error, setError] = useState<string>();
  const [saving, setSaving] = useState(false);
  const [created, setCreated] = useState<{ name: string; agentKey: string }>();
  const [copied, setCopied] = useState(false);

  const apiUrl = typeof window === "undefined" ? "http://localhost:8000" : window.location.origin;
  const command = created ? agentCommand(apiUrl, created.agentKey) : "";

  function reset() {
    setName("");
    setError(undefined);
    setCreated(undefined);
    setCopied(false);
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
        {!created ? (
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
