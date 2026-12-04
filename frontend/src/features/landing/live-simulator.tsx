"use client";

import { useEffect, useMemo, useState } from "react";
import { Activity, BellRing, Cpu, Server, Sparkles, Zap, type LucideIcon } from "lucide-react";
import { MetricChart, type ChartSeries } from "@/components/charts/metric-chart";
import { StatCard } from "@/components/common/stat-card";
import { HealthBadge } from "@/components/common/status-badges";
import { UsageBar } from "@/components/common/usage-bar";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { CRITICAL_AT, WARN_AT } from "@/lib/health";
import { seeded } from "@/lib/random";
import { cn } from "@/lib/utils";

// A self-contained demo for the landing page. Everything here is generated in the
// browser from local numbers: no API calls, no login, nothing leaves the page.

type Scenario = "normal" | "spike" | "storm";
type Health = "healthy" | "warning" | "critical" | "offline";
type Point = { time: string; cpu: number; peak: number; memory: number };
type Host = { name: string; role: string; cpu: number; memory: number; offline?: boolean };

const SCENARIOS: { id: Scenario; label: string; icon: LucideIcon }[] = [
  { id: "normal", label: "Normal Load", icon: Activity },
  { id: "spike", label: "CPU Spike", icon: Zap },
  { id: "storm", label: "Alert Storm", icon: BellRing },
];

const HOSTS: Omit<Host, "cpu" | "memory">[] = [
  { name: "web-01", role: "nginx · eu-west" },
  { name: "web-02", role: "nginx · eu-west" },
  { name: "db-01", role: "postgres · primary" },
  { name: "worker-01", role: "queue · jobs" },
];

// Where each host's CPU and memory drift towards in each scenario.
const TARGETS: Record<Scenario, { cpu: number; memory: number; offline?: boolean }[]> = {
  normal: [
    { cpu: 32, memory: 52 },
    { cpu: 28, memory: 49 },
    { cpu: 41, memory: 63 },
    { cpu: 24, memory: 44 },
  ],
  spike: [
    { cpu: 46, memory: 55 },
    { cpu: 97, memory: 71 },
    { cpu: 52, memory: 64 },
    { cpu: 30, memory: 45 },
  ],
  storm: [
    { cpu: 95, memory: 80 },
    { cpu: 86, memory: 83 },
    { cpu: 78, memory: 95 },
    { cpu: 0, memory: 0, offline: true },
  ],
};

const POINTS = 30;
const TICK_MS = 2000;
const SERIES: ChartSeries[] = [
  { key: "cpu", label: "CPU (avg)", color: "var(--chart-1)" },
  { key: "peak", label: "CPU (peak)", color: "var(--chart-2)" },
  { key: "memory", label: "Memory (avg)", color: "var(--chart-3)" },
];

const clamp = (v: number) => Math.max(1, Math.min(100, v));
const round = (v: number) => Math.round(v * 10) / 10;
// Relative labels keep the server and browser render identical (no clock times).
const label = (i: number) => (i === POINTS - 1 ? "now" : `-${(POINTS - 1 - i) * (TICK_MS / 1000)}s`);

function step(hosts: Host[], scenario: Scenario, rand: () => number): Host[] {
  return hosts.map((h, i) => {
    const t = TARGETS[scenario][i]!;
    if (t.offline) return { ...h, offline: true };
    const jitter = (amount: number) => (rand() - 0.5) * amount;
    // Start an offline host from a believable value when it comes back.
    const from = h.offline ? { cpu: 20, memory: 40 } : h;
    return {
      ...h,
      offline: false,
      cpu: clamp(from.cpu + (t.cpu - from.cpu) * 0.35 + jitter(6)),
      memory: clamp(from.memory + (t.memory - from.memory) * 0.35 + jitter(2)),
    };
  });
}

function summarise(hosts: Host[], i: number): Point {
  const online = hosts.filter((h) => !h.offline);
  const avg = (k: "cpu" | "memory") => (online.length ? online.reduce((s, h) => s + h[k], 0) / online.length : 0);
  return {
    time: label(i),
    cpu: round(avg("cpu")),
    peak: round(Math.max(0, ...online.map((h) => h.cpu))),
    memory: round(avg("memory")),
  };
}

function initial() {
  const rand = seeded("clouddesk-landing");
  let hosts: Host[] = HOSTS.map((h, i) => ({ ...h, ...TARGETS.normal[i]! }));
  const points: Point[] = [];
  for (let i = 0; i < POINTS; i++) {
    hosts = step(hosts, "normal", rand);
    points.push(summarise(hosts, i));
  }
  return { hosts, points };
}

const healthOf = (h: Host): Health => {
  if (h.offline) return "offline";
  const worst = Math.max(h.cpu, h.memory);
  return worst >= CRITICAL_AT ? "critical" : worst >= WARN_AT ? "warning" : "healthy";
};

export function LiveSimulator() {
  const [scenario, setScenario] = useState<Scenario>("normal");
  const [state, setState] = useState(initial);
  const [ticks, setTicks] = useState(0); // ticks since the scenario last changed

  useEffect(() => {
    const rand = Math.random;
    const id = window.setInterval(() => {
      setState((prev) => {
        const hosts = step(prev.hosts, scenario, rand);
        const points = [...prev.points.slice(1), summarise(hosts, POINTS - 1)].map((p, i) => ({ ...p, time: label(i) }));
        return { hosts, points };
      });
      setTicks((t) => t + 1);
    }, TICK_MS);
    return () => window.clearInterval(id);
  }, [scenario]);

  const choose = (s: Scenario) => {
    if (s === scenario) return;
    setScenario(s);
    setTicks(0);
    // Move one step straight away so the click feels instant.
    setState((prev) => {
      const hosts = step(prev.hosts, s, Math.random);
      return { hosts, points: [...prev.points.slice(1), summarise(hosts, POINTS - 1)].map((p, i) => ({ ...p, time: label(i) })) };
    });
  };

  const { hosts, points } = state;
  const healths = hosts.map(healthOf);
  const healthy = healths.filter((h) => h === "healthy").length;
  const latest = points[points.length - 1]!;
  const alerts = useMemo(() => alertsFor(scenario, hosts, ticks), [scenario, hosts, ticks]);
  const overall: Health = healths.includes("critical") || healths.includes("offline") ? "critical" : healths.includes("warning") ? "warning" : "healthy";

  return (
    <Card className="bg-card/80 gap-4 py-4 shadow-2xl shadow-black/40 backdrop-blur sm:py-5">
      <CardHeader className="px-4 sm:px-5">
        <CardTitle className="flex items-center gap-2">
          <span className="relative flex size-2">
            <span className="bg-ok absolute inline-flex size-full animate-ping rounded-full opacity-60" />
            <span className="bg-ok relative inline-flex size-2 rounded-full" />
          </span>
          Live Infrastructure Simulator
          <span className="ml-auto pl-2 font-normal">
            <HealthBadge health={overall} />
          </span>
        </CardTitle>
        <CardDescription>Demo data generated in your browser. Pick a scenario and watch the fleet react.</CardDescription>
      </CardHeader>

      <CardContent className="space-y-4 px-4 sm:px-5">
        <div role="radiogroup" aria-label="Simulation scenario" className="bg-background/60 grid grid-cols-3 gap-1 rounded-lg border p-1">
          {SCENARIOS.map(({ id, label: text, icon: Icon }) => {
            const active = id === scenario;
            return (
              <button
                key={id}
                type="button"
                role="radio"
                aria-checked={active}
                onClick={() => choose(id)}
                className={cn(
                  "focus-visible:ring-ring/50 flex items-center justify-center gap-1.5 rounded-md px-2 py-1.5 text-xs font-medium transition-colors outline-none focus-visible:ring-[3px] sm:text-sm",
                  active ? "bg-secondary text-foreground shadow-xs" : "text-muted-foreground hover:text-foreground",
                )}
              >
                <Icon className={cn("hidden size-3.5 shrink-0 sm:block", active && (id === "normal" ? "text-ok" : id === "spike" ? "text-warn" : "text-bad"))} />
                <span className="truncate">{text}</span>
              </button>
            );
          })}
        </div>

        <div className="grid grid-cols-2 gap-3 lg:grid-cols-4">
          <StatCard label="Healthy servers" value={`${healthy}/${hosts.length}`} icon={Server} tone={healthy === hosts.length ? "ok" : healthy >= 2 ? "warn" : "bad"} className="p-3 sm:p-4" />
          <StatCard label="Peak CPU" value={`${Math.round(latest.peak)}%`} icon={Cpu} tone={latest.peak >= CRITICAL_AT ? "bad" : latest.peak >= WARN_AT ? "warn" : "brand"} className="p-3 sm:p-4" />
          <StatCard label="Open alerts" value={alerts.open} icon={BellRing} tone={alerts.open === 0 ? "ok" : alerts.open > 5 ? "bad" : "warn"} className="p-3 sm:p-4" />
          <StatCard label="Uptime (30d)" value={scenario === "storm" ? "99.71%" : "99.98%"} icon={Activity} tone={scenario === "storm" ? "warn" : "ok"} className="p-3 sm:p-4" />
        </div>

        <div className="grid gap-4 lg:grid-cols-5">
          <div className="bg-background/40 rounded-lg border p-3 lg:col-span-3">
            <MetricChart data={points} series={SERIES} unit="%" yMax={100} height={190} />
          </div>

          <div className="bg-background/40 divide-y rounded-lg border lg:col-span-2">
            {hosts.map((h, i) => (
              <div key={h.name} className="flex items-center gap-3 px-3 py-2.5">
                <div className="min-w-0 flex-1">
                  <p className="truncate font-mono text-xs font-medium">{h.name}</p>
                  <p className="text-muted-foreground truncate text-[11px]">{h.role}</p>
                </div>
                {h.offline ? (
                  <span className="text-muted-foreground w-[6.5rem] text-right text-xs">no heartbeat</span>
                ) : (
                  <UsageBar value={h.cpu} barClassName="w-14" />
                )}
                <span className="w-[4.5rem] text-right">
                  <HealthBadge health={healths[i]!} />
                </span>
              </div>
            ))}
          </div>
        </div>

        <div
          aria-live="polite"
          className={cn(
            "flex items-start gap-3 rounded-lg border px-3 py-2.5 text-sm",
            scenario === "normal" && "border-primary/25 bg-primary/5",
            scenario === "spike" && "border-warn/30 bg-warn/5",
            scenario === "storm" && "border-bad/30 bg-bad/5",
          )}
        >
          <Sparkles className={cn("mt-0.5 size-4 shrink-0", scenario === "normal" ? "text-primary" : scenario === "spike" ? "text-warn" : "text-bad")} />
          <p className="min-w-0">
            <span className="font-medium">{alerts.title}</span>{" "}
            <span className="text-muted-foreground">{alerts.detail}</span>
          </p>
        </div>
      </CardContent>
    </Card>
  );
}

// The insight line under the chart, and how many alerts are open.
function alertsFor(scenario: Scenario, hosts: Host[], ticks: number) {
  if (scenario === "normal") {
    return {
      open: 0,
      title: "Predictive Insights: all clear.",
      detail: "No anomalies in the last hour. db-01 disk is forecast to reach 90% in 41 days.",
    };
  }
  if (scenario === "spike") {
    const web02 = hosts[1]!;
    const z = Math.min(5.8, 1.2 + (web02.cpu - 28) / 14).toFixed(1);
    return {
      open: web02.cpu >= CRITICAL_AT ? 2 : 1,
      title: "Anomaly detected on web-02.",
      detail: `CPU at ${Math.round(web02.cpu)}% is ${z}σ above its usual level (Z-score). A CPU alert has fired.`,
    };
  }
  const raw = Math.min(48, 14 + ticks * 3);
  const incidents = raw > 30 ? 3 : 2;
  return {
    open: raw,
    title: `Smart Alerts: ${raw} alerts grouped into ${incidents} incidents.`,
    detail: "worker-01 stopped sending heartbeats and db-01 memory is critical. Related alerts are bundled so you get paged once.",
  };
}
