"use client";

import { useState } from "react";
import { Check, Copy, Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";

const installCommand = `curl -fsSL https://get.clouddesk.io/agent.sh | sudo sh -s -- \\
  --key <YOUR_AGENT_KEY>`;

// Shows how to install the agent. In the real app, "Add server" will first call
// POST /servers, which returns the agent key (shown only once).
export function AddServerSheet() {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    await navigator.clipboard?.writeText(installCommand).catch(() => {});
    setCopied(true);
    setTimeout(() => setCopied(false), 1500);
  };

  return (
    <Sheet>
      <SheetTrigger asChild>
        <Button size="sm">
          <Plus /> Add server
        </Button>
      </SheetTrigger>
      <SheetContent className="w-full gap-0 sm:max-w-md">
        <div className="border-b p-6">
          <SheetTitle>Add a server</SheetTitle>
          <SheetDescription className="mt-1">
            Install the CloudDesk agent. It sends CPU, memory, disk and network data every 30 seconds.
          </SheetDescription>
        </div>
        <ol className="space-y-6 p-6 text-sm">
          <li>
            <p className="font-medium">1. Create an agent key</p>
            <p className="text-muted-foreground mt-1">
              When the backend is connected, a key is created here and shown once. Keep it secret.
            </p>
          </li>
          <li>
            <p className="font-medium">2. Run this on your server</p>
            <div className="bg-background relative mt-2 rounded-md border">
              <pre className="overflow-x-auto p-3 pr-10 font-mono text-xs leading-relaxed">{installCommand}</pre>
              <Button variant="ghost" size="icon-sm" className="absolute top-1.5 right-1.5" onClick={copy} aria-label="Copy command">
                {copied ? <Check className="text-ok" /> : <Copy />}
              </Button>
            </div>
          </li>
          <li>
            <p className="font-medium">3. Wait about a minute</p>
            <p className="text-muted-foreground mt-1">The server appears in this list once the agent sends its first data.</p>
          </li>
        </ol>
      </SheetContent>
    </Sheet>
  );
}
