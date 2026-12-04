"use client";

import { useState } from "react";
import { Bot, Info, Lightbulb, ListChecks, Search, X } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { cn } from "@/lib/utils";
import { diagnoseIncident } from "@/services/insights";
import type { IncidentDiagnosis, IncidentRecord } from "@/types/monitoring";

// "Diagnose incident": the backend gathers this incident's alerts, metrics, uptime checks
// and recent logs, removes secrets/emails/IPs, and asks a free AI model (Gemini or Groq)
// for a root cause. With no AI key configured it uses built-in rules instead.

export function useDiagnosis(incident: IncidentRecord) {
  const [diagnosis, setDiagnosis] = useState<IncidentDiagnosis | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState(false);

  async function run() {
    setOpen(true);
    setLoading(true);
    setError(null);
    try {
      setDiagnosis(await diagnoseIncident(incident));
    } catch (e) {
      setError(e instanceof Error ? e.message : "Couldn't diagnose this incident.");
    } finally {
      setLoading(false);
    }
  }
  return { diagnosis, loading, error, open, run, close: () => setOpen(false) };
}

const confidenceTone = { high: "bg-ok/12 text-ok", medium: "bg-warn/12 text-warn", low: "bg-secondary text-muted-foreground" };
const sourceLabel = { gemini: "Google Gemini", groq: "Groq", rules: "Built-in rules" };

export function DiagnoseButton({ onClick, loading }: { onClick: () => void; loading: boolean }) {
  return (
    <Button variant="outline" size="sm" onClick={onClick} disabled={loading}>
      <Search /> {loading ? "Diagnosing…" : "Diagnose incident"}
    </Button>
  );
}

export function DiagnosisCard({ state }: { state: ReturnType<typeof useDiagnosis> }) {
  const { diagnosis: d, loading, error, open, run, close } = state;
  if (!open) return null;
  return (
    <Card className="border-primary/30 mb-4" aria-live="polite" aria-busy={loading}>
      <CardHeader className="flex flex-row items-start justify-between gap-3">
        <CardTitle className="flex items-center gap-2">
          <Bot className="text-primary size-4" /> Root-cause analysis
        </CardTitle>
        <div className="flex items-center gap-2">
          {d && !loading && (
            <>
              <span className="text-muted-foreground text-xs">{sourceLabel[d.source]}{d.model ? ` · ${d.model}` : ""}</span>
              <span className={cn("rounded-md px-2 py-0.5 text-xs font-medium capitalize", confidenceTone[d.confidence])}>{d.confidence} confidence</span>
            </>
          )}
          <Button variant="ghost" size="icon" className="size-7" onClick={close} aria-label="Close analysis"><X /></Button>
        </div>
      </CardHeader>
      <CardContent>
        {loading ? (
          <div className="space-y-3">
            <p className="text-muted-foreground text-sm">Reading alerts, metrics and recent logs…</p>
            <Skeleton className="h-4 w-full" />
            <Skeleton className="h-4 w-4/5" />
            <Skeleton className="h-4 w-3/5" />
          </div>
        ) : error ? (
          <div className="flex items-center justify-between gap-3">
            <p className="text-bad text-sm" role="alert">{error}</p>
            <Button size="sm" variant="outline" onClick={run}>Try again</Button>
          </div>
        ) : d ? (
          <div className="space-y-5">
            <section>
              <h3 className="text-muted-foreground mb-1.5 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide"><Lightbulb className="size-3.5" /> Likely cause</h3>
              <p className="text-sm leading-relaxed">{d.root_cause}</p>
            </section>
            {d.suggested_fix.length > 0 && (
              <section>
                <h3 className="text-muted-foreground mb-1.5 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide"><ListChecks className="size-3.5" /> Suggested fix</h3>
                <ol className="list-decimal space-y-1 pl-5 text-sm">
                  {d.suggested_fix.map((step) => <li key={step}>{step}</li>)}
                </ol>
              </section>
            )}
            {d.evidence.length > 0 && (
              <section>
                <h3 className="text-muted-foreground mb-1.5 text-xs font-medium uppercase tracking-wide">Based on</h3>
                <ul className="text-muted-foreground list-disc space-y-0.5 pl-5 text-sm">
                  {d.evidence.map((e) => <li key={e} className="break-words">{e}</li>)}
                </ul>
              </section>
            )}
            <p className="text-muted-foreground flex items-start gap-1.5 text-xs">
              <Info className="mt-px size-3.5 shrink-0" />
              <span>
                {d.note ? `${d.note} ` : ""}
                {d.source === "rules"
                  ? "Add GEMINI_API_KEY or GROQ_API_KEY to the backend's .env for AI answers."
                  : "AI suggestions can be wrong: check them before acting. Secrets, emails and IPs were removed before sending."}
              </span>
            </p>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
