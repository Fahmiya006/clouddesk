"use client";

import { useEffect, useState } from "react";
import { BellOff, Layers, Timer, Waves } from "lucide-react";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { formatDuration } from "@/lib/format";
import { cn } from "@/lib/utils";
import { getNoiseReport } from "@/services/insights";
import type { NoiseReport } from "@/types/monitoring";

// "Noise Reduction & Incident Efficiency": how many raw alerts were grouped into each
// incident (alerts that fire within 5 minutes on related servers/apps share one incident),
// which services make the most noise, and how long incidents take to resolve.

const dayAfter = (date: string) => {
  const d = new Date(date + "T00:00:00Z");
  d.setUTCDate(d.getUTCDate() + 1);
  return d.toISOString();
};

function Kpi({ icon: Icon, label, value, hint }: { icon: typeof Layers; label: string; value: string; hint: string }) {
  return (
    <div className="rounded-lg border p-3">
      <p className="text-muted-foreground flex items-center gap-1.5 text-xs font-medium"><Icon className="size-3.5" /> {label}</p>
      <p className="mt-1 text-2xl font-semibold tabular-nums">{value}</p>
      <p className="text-muted-foreground mt-0.5 text-xs">{hint}</p>
    </div>
  );
}

export function NoiseReductionCard({ from, to }: { from: string; to: string }) {
  const [data, setData] = useState<NoiseReport | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [period, setPeriod] = useState(`${from}|${to}`);

  // A new period from the filters: show the loading state until it arrives.
  if (period !== `${from}|${to}`) {
    setPeriod(`${from}|${to}`);
    setLoading(true);
  }

  useEffect(() => {
    let current = true;
    getNoiseReport(`${from}T00:00:00Z`, dayAfter(to))
      .then((d) => current && (setData(d), setError(null)))
      .catch((e) => current && setError(e instanceof Error ? e.message : "Couldn't load the noise report."))
      .finally(() => current && setLoading(false));
    return () => {
      current = false;
    };
  }, [from, to]);

  const mttr = data?.mean_time_to_resolve_seconds;
  const maxShare = Math.max(1, ...(data?.top_noisy_services.map((s) => s.share_percent) ?? []));

  return (
    <Card className="break-inside-avoid">
      <CardHeader>
        <CardTitle className="flex items-center gap-2"><BellOff className="text-primary size-4" /> Noise reduction &amp; incident efficiency</CardTitle>
        <CardDescription>
          Related alerts that fire within 5 minutes of each other are grouped into one incident, led by the earliest &quot;trigger&quot; alert.
        </CardDescription>
      </CardHeader>
      <CardContent>
        {error ? (
          <p className="text-bad text-sm" role="alert">{error}</p>
        ) : !data ? (
          <div className="grid gap-3 sm:grid-cols-3">
            {[0, 1, 2].map((i) => <Skeleton key={i} className="h-24" />)}
          </div>
        ) : data.raw_alerts === 0 ? (
          <p className="text-muted-foreground text-sm">No alerts fired in this period. Nothing to compress.</p>
        ) : (
          <div className={cn("space-y-5", loading && "opacity-60")}>
            <div className="grid gap-3 sm:grid-cols-3">
              <Kpi
                icon={Layers}
                label="Alert compression"
                value={data.compression_ratio !== null ? `${data.compression_ratio.toFixed(1)} : 1` : "–"}
                hint={
                  data.incidents
                    ? `${data.alerts_in_incidents} alerts → ${data.incidents} incident${data.incidents === 1 ? "" : "s"}` +
                      (data.noise_reduction_percent !== null ? ` (${data.noise_reduction_percent}% less noise)` : "")
                    : "No incidents opened"
                }
              />
              <Kpi
                icon={Waves}
                label="Alert groups"
                value={data.group_compression_ratio !== null ? `${data.group_compression_ratio.toFixed(1)} : 1` : "–"}
                hint={`${data.raw_alerts} raw alerts (all severities) in ${data.alert_groups} group${data.alert_groups === 1 ? "" : "s"}`}
              />
              <Kpi
                icon={Timer}
                label="Avg resolution time"
                value={mttr ? formatDuration(Math.max(1, Math.round(mttr / 60))) : "–"}
                hint={`${data.resolved_incidents} resolved incident${data.resolved_incidents === 1 ? "" : "s"}`}
              />
            </div>

            <section aria-labelledby="noisy-title">
              <h3 id="noisy-title" className="text-muted-foreground mb-2 text-xs font-medium uppercase tracking-wide">Top noisy services</h3>
              <ul className="space-y-3">
                {data.top_noisy_services.map((s) => (
                  <li key={`${s.kind}-${s.name}`} className="grid grid-cols-[minmax(0,10rem)_1fr_auto] items-center gap-3">
                    <div className="min-w-0">
                      <p className="truncate text-sm font-medium">{s.name}</p>
                      <p className="text-muted-foreground text-xs capitalize">{s.kind}</p>
                    </div>
                    <div className="bg-secondary h-2 overflow-hidden rounded-full" aria-hidden>
                      <div className="bg-warn h-full rounded-full" style={{ width: `${(s.share_percent / maxShare) * 100}%` }} />
                    </div>
                    <p className="text-right text-xs tabular-nums">
                      <span className="text-sm font-medium">{s.alerts}</span> alerts · {s.share_percent}%
                      <span className="text-muted-foreground block">
                        {s.flapping_alerts} flapping · {s.incidents} incident{s.incidents === 1 ? "" : "s"}
                      </span>
                    </p>
                  </li>
                ))}
              </ul>
              <p className="text-muted-foreground mt-3 text-xs">&quot;Flapping&quot; alerts recovered within 5 minutes: good candidates for a longer &quot;for&quot; duration or a higher threshold.</p>
            </section>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
