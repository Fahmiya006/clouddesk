"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { Activity, HardDrive, RefreshCw, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { getPredictiveInsights } from "@/services/insights";
import type { AnomalyMethod, DiskForecast, DiskForecastStatus, PredictiveInsights } from "@/types/monitoring";

// "Predictive Insights": unusual CPU/memory spikes (Z-score or Isolation Forest, last 24 h)
// and when each disk will reach 95% (linear regression over the last 7 days).
// Loads in the browser after the page, so the rest of Analytics never waits for it.

const METHODS: { value: AnomalyMethod; label: string; hint: string }[] = [
  { value: "zscore", label: "Z-score", hint: "Flags values 3+ standard deviations above each server's normal level." },
  { value: "isolation_forest", label: "Isolation Forest", hint: "A machine-learning model that spots unusual CPU + memory combinations." },
];

const STATUS: Record<DiskForecastStatus, { label: string; tone: string }> = {
  full: { label: "Full", tone: "bg-bad/12 text-bad" },
  critical: { label: "< 24 h", tone: "bg-bad/12 text-bad" },
  warning: { label: "< 7 days", tone: "bg-warn/12 text-warn" },
  ok: { label: "Later", tone: "bg-ok/12 text-ok" },
  stable: { label: "Stable", tone: "bg-secondary text-muted-foreground" },
  insufficient_data: { label: "Not enough data", tone: "bg-secondary text-muted-foreground" },
};

const metricName = { cpu_percent: "CPU", memory_percent: "Memory" } as const;

function eta(f: DiskForecast) {
  if (f.status === "full") return "Already at 95% or more";
  if (f.status === "insufficient_data") return `Needs a few hours of data (${f.samples} samples so far)`;
  if (f.status === "stable" || f.hours_left === null) return "Not growing: no risk of filling up";
  const h = f.hours_left;
  const when = h < 48 ? `${Math.round(h)} hours` : `${Math.round(h / 24)} days`;
  return `Reaches 95% in about ${when}`;
}

function confidenceText(c: number | null) {
  if (c === null) return null;
  if (c >= 0.8) return "high confidence";
  if (c >= 0.5) return "medium confidence";
  return "rough estimate";
}

export function PredictiveInsightsCard() {
  const [method, setMethod] = useState<AnomalyMethod>("zscore");
  const [data, setData] = useState<PredictiveInsights | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [reloads, setReloads] = useState(0);

  // Fetch whenever the method changes or Refresh is pressed. Results from an older
  // request are ignored, so switching quickly never shows the wrong method's data.
  useEffect(() => {
    let current = true;
    getPredictiveInsights(method)
      .then((d) => current && (setData(d), setError(null)))
      .catch((e) => current && setError(e instanceof Error ? e.message : "Couldn't load insights."))
      .finally(() => current && setLoading(false));
    return () => {
      current = false;
    };
  }, [method, reloads]);

  function choose(m: AnomalyMethod) {
    if (m === method) return;
    setLoading(true);
    setMethod(m);
  }
  function refresh() {
    setLoading(true);
    setReloads((n) => n + 1);
  }

  const forecasts = data?.disk_forecasts.filter((f) => f.status !== "insufficient_data") ?? [];
  const waiting = (data?.disk_forecasts.length ?? 0) - forecasts.length;

  return (
    <Card className="mb-6 break-inside-avoid">
      <CardHeader className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div>
          <CardTitle className="flex items-center gap-2">
            <Sparkles className="text-primary size-4" /> Predictive insights
          </CardTitle>
          <CardDescription className="mt-1.5">
            Unusual spikes in the last 24 hours, and when each disk will fill up, based on the last 7 days.
            {data && <span suppressHydrationWarning> Updated {timeAgo(data.generated_at)}.</span>}
          </CardDescription>
        </div>
        <div className="flex items-center gap-2 print:hidden">
          <div role="radiogroup" aria-label="Spike detection method" className="bg-secondary flex rounded-md p-0.5">
            {METHODS.map((m) => (
              <button
                key={m.value}
                role="radio"
                aria-checked={method === m.value}
                aria-label={m.label}
                title={m.hint}
                onClick={() => choose(m.value)}
                className={cn(
                  "whitespace-nowrap rounded px-2.5 py-1 text-xs font-medium transition-colors",
                  method === m.value ? "bg-card text-foreground shadow-sm" : "text-muted-foreground hover:text-foreground",
                )}
              >
                {m.label}
              </button>
            ))}
          </div>
          <Button variant="ghost" size="icon" className="size-8" onClick={refresh} disabled={loading} aria-label="Refresh insights">
            <RefreshCw className={cn(loading && "animate-spin")} />
          </Button>
        </div>
      </CardHeader>
      <CardContent>
        {error ? (
          <p className="text-bad text-sm" role="alert">{error}</p>
        ) : loading && !data ? (
          <div className="grid gap-6 lg:grid-cols-2">
            {[0, 1].map((i) => (
              <div key={i} className="space-y-3">
                <Skeleton className="h-4 w-32" />
                <Skeleton className="h-12 w-full" />
                <Skeleton className="h-12 w-full" />
              </div>
            ))}
          </div>
        ) : data && data.servers_analyzed === 0 ? (
          <p className="text-muted-foreground text-sm">Add a server and let the agent report for a few hours to see predictions here.</p>
        ) : data ? (
          <div className={cn("grid gap-6 lg:grid-cols-2", loading && "opacity-60")}>
            <section aria-labelledby="spikes-title">
              <h3 id="spikes-title" className="text-muted-foreground mb-2 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide">
                <Activity className="size-3.5" /> Unusual spikes ({data.spikes.length})
              </h3>
              {data.spikes.length === 0 ? (
                <p className="text-muted-foreground rounded-lg border border-dashed p-4 text-sm">No unusual CPU or memory spikes. Everything looks normal.</p>
              ) : (
                <ul className="divide-y rounded-lg border">
                  {data.spikes.slice(0, 6).map((s) => (
                    <li key={`${s.server_id}-${s.metric}-${s.start}`} className="flex items-center justify-between gap-3 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm">
                          <Link href={`/servers/${s.server_id}`} className="font-medium hover:underline">{s.server_name}</Link>
                          <span className="text-muted-foreground">: {metricName[s.metric]} hit {s.peak}%</span>
                        </p>
                        <p className="text-muted-foreground text-xs" suppressHydrationWarning>
                          Normal is about {s.baseline}% · {timeAgo(s.start)}
                        </p>
                      </div>
                      <span className="bg-warn/12 text-warn shrink-0 rounded-md px-2 py-0.5 text-xs font-medium tabular-nums" title="How many standard deviations above average">
                        {s.score.toFixed(1)}σ
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section aria-labelledby="disk-title">
              <h3 id="disk-title" className="text-muted-foreground mb-2 flex items-center gap-1.5 text-xs font-medium uppercase tracking-wide">
                <HardDrive className="size-3.5" /> Disk full forecast
              </h3>
              {forecasts.length === 0 ? (
                <p className="text-muted-foreground rounded-lg border border-dashed p-4 text-sm">Not enough disk history yet. Forecasts appear after a few hours of data.</p>
              ) : (
                <ul className="divide-y rounded-lg border">
                  {forecasts.slice(0, 6).map((f) => (
                    <li key={f.server_id} className="flex items-center justify-between gap-3 px-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-sm">
                          <Link href={`/servers/${f.server_id}`} className="font-medium hover:underline">{f.server_name}</Link>
                          <span className="text-muted-foreground"> · {f.current_percent}% used</span>
                        </p>
                        <p className="text-muted-foreground text-xs">
                          {eta(f)}
                          {f.growth_per_day !== null && f.growth_per_day > 0 && ` · +${f.growth_per_day}%/day`}
                          {f.hours_left !== null && f.status !== "full" && confidenceText(f.confidence) && ` · ${confidenceText(f.confidence)}`}
                        </p>
                      </div>
                      <span className={cn("shrink-0 rounded-md px-2 py-0.5 text-xs font-medium", STATUS[f.status].tone)}>{STATUS[f.status].label}</span>
                    </li>
                  ))}
                </ul>
              )}
              {waiting > 0 && <p className="text-muted-foreground mt-2 text-xs">{waiting} server{waiting === 1 ? "" : "s"} still collecting data.</p>}
            </section>
          </div>
        ) : null}
      </CardContent>
    </Card>
  );
}
