"use client";

import { useEffect, useState } from "react";
import { Check, Copy } from "lucide-react";
import { Button } from "@/components/ui/button";

// The agent command, as in agent/README.md: install from the repo's agent/ folder,
// then start it with the URL and the key shown once on the "Add server" screen.
export const INSTALL_COMMAND =
  "pip install ./agent && CLOUDDESK_API_URL=https://clouddesk.example.com CLOUDDESK_AGENT_KEY=cd_agent_... clouddesk-agent";

export function InstallSnippet() {
  const [copied, setCopied] = useState(false);

  useEffect(() => {
    if (!copied) return;
    const id = window.setTimeout(() => setCopied(false), 2000);
    return () => window.clearTimeout(id);
  }, [copied]);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(INSTALL_COMMAND);
      setCopied(true);
    } catch {
      // Clipboard can be blocked (e.g. plain http); the text is still selectable.
    }
  };

  return (
    <div className="bg-background overflow-hidden rounded-lg border">
      <div className="bg-secondary/40 flex items-center gap-2 border-b px-3 py-1.5">
        <span className="bg-bad/70 size-2.5 rounded-full" />
        <span className="bg-warn/70 size-2.5 rounded-full" />
        <span className="bg-ok/70 size-2.5 rounded-full" />
        <span className="text-muted-foreground ml-2 font-mono text-[11px]">bash · your Linux server</span>
        <Button variant="ghost" size="sm" className="ml-auto h-7" onClick={copy} aria-label="Copy install command">
          {copied ? <Check className="text-ok" /> : <Copy />}
          <span className="text-xs">{copied ? "Copied" : "Copy"}</span>
        </Button>
      </div>
      <pre className="p-4 font-mono text-xs leading-relaxed whitespace-pre-wrap [overflow-wrap:anywhere] sm:text-[13px]">
        <code>
          <span className="text-muted-foreground select-none">$ </span>
          <span className="text-chart-3">pip install</span> ./agent <span className="text-muted-foreground">&amp;&amp;</span>{" "}
          <span className="text-chart-2">CLOUDDESK_API_URL</span>=https://clouddesk.example.com{" "}
          <span className="text-chart-2">CLOUDDESK_AGENT_KEY</span>=cd_agent_...{" "}
          <span className="text-primary">clouddesk-agent</span>
        </code>
      </pre>
      <span aria-live="polite" className="sr-only">{copied ? "Command copied" : ""}</span>
    </div>
  );
}
