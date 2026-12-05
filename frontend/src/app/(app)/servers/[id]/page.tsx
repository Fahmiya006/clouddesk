import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, Cpu, Gauge, HardDrive, MemoryStick } from "lucide-react";
import { HealthBadge } from "@/components/common/status-badges";
import { UsageBar } from "@/components/common/usage-bar";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { ServerCharts } from "@/features/servers/server-charts";
import { ServerEvents } from "@/features/servers/server-events";
import { formatBitrate, formatUptime, timeAgo } from "@/lib/format";
import { getServer } from "@/services/servers";

function Metric({ icon: Icon, label, value, detail }: { icon: typeof Cpu; label: string; value: number; detail: string }) {
  return (
    <div className="bg-card rounded-xl border p-4 sm:p-5">
      <p className="text-muted-foreground flex items-center gap-2 text-xs font-medium sm:text-sm">
        <Icon className="size-4" /> {label}
      </p>
      <p className="mt-3 text-2xl font-semibold tabular-nums sm:text-3xl">{Math.round(value)}%</p>
      <UsageBar value={value} showLabel={false} className="mt-3" barClassName="w-full" />
      <p className="text-muted-foreground mt-2 text-xs">{detail}</p>
    </div>
  );
}

export default async function ServerDetailsPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const detail = await getServer(id);
  if (!detail) notFound();

  const { server: s, health, metrics, volumes, events } = detail;
  const l = s.latest;

  const info = ([
    ["Hostname", <span key="h" className="font-mono">{s.hostname}</span>],
    s.ip ? ["IP address", <span key="ip" className="font-mono">{s.ip}</span>] : null,
    s.os ? ["Operating system", s.os] : null,
    s.region ? ["Region", s.region] : null,
    s.cpu_cores ? ["CPU", `${s.cpu_cores} cores`] : null,
    s.memory_gb ? ["Memory", `${s.memory_gb} GB`] : null,
    s.uptime_seconds != null ? ["Uptime", formatUptime(s.uptime_seconds)] : null,
    s.agent_version ? ["Agent", `v${s.agent_version}`] : null,
    ["Last seen", <span key="ls" suppressHydrationWarning>{s.last_seen_at ? timeAgo(s.last_seen_at) : "never"}</span>],
  ] as ([string, React.ReactNode] | null)[]).filter((x): x is [string, React.ReactNode] => x !== null);

  return (
    <>
      <Link href="/servers" className="text-muted-foreground hover:text-foreground mb-4 inline-flex items-center gap-1.5 text-sm">
        <ArrowLeft className="size-4" /> Servers
      </Link>

      <div className="mb-6 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-xl font-semibold tracking-tight sm:text-2xl">{s.name}</h1>
            <HealthBadge health={health} />
          </div>
          <p className="text-muted-foreground mt-1 text-sm">
            {[s.os, s.region].filter(Boolean).join(" · ")}
            {s.ip && <> · <span className="font-mono">{s.ip}</span></>}
          </p>
        </div>
        <div className="flex flex-wrap gap-1.5">
          {s.tags.map((t) => (
            <Badge key={t} variant="secondary">{t}</Badge>
          ))}
        </div>
      </div>

      {l && (
        <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          <Metric icon={Cpu} label="CPU" value={l.cpu_percent} detail={s.cpu_cores ? `${s.cpu_cores} cores · load ${l.load_1m}` : `load ${l.load_1m}`} />
          <Metric icon={MemoryStick} label="Memory" value={l.memory_percent} detail={s.memory_gb ? `${Math.round((l.memory_percent / 100) * s.memory_gb * 10) / 10} of ${s.memory_gb} GB` : "used"} />
          <Metric icon={HardDrive} label="Disk" value={l.disk_percent} detail={s.disk_gb ? `${Math.round((l.disk_percent / 100) * s.disk_gb)} of ${s.disk_gb} GB` : "used"} />
          <div className="bg-card rounded-xl border p-4 sm:p-5">
            <p className="text-muted-foreground flex items-center gap-2 text-xs font-medium sm:text-sm">
              <Gauge className="size-4" /> Network
            </p>
            <p className="mt-3 text-sm"><span className="text-muted-foreground">In</span> <span className="font-semibold tabular-nums">{formatBitrate(l.net_in_bytes_per_sec)}</span></p>
            <p className="mt-1 text-sm"><span className="text-muted-foreground">Out</span> <span className="font-semibold tabular-nums">{formatBitrate(l.net_out_bytes_per_sec)}</span></p>
          </div>
        </div>
      )}

      <div className="mt-8 grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <ServerCharts metrics={metrics} serverId={s.id} />
        </div>

        <div className="space-y-4 xl:pt-11">
          <Card>
            <CardHeader><CardTitle>System</CardTitle></CardHeader>
            <CardContent>
              <dl className="divide-y text-sm">
                {info.map(([k, v]) => (
                  <div key={k} className="flex justify-between gap-4 py-2 first:pt-0 last:pb-0">
                    <dt className="text-muted-foreground">{k}</dt>
                    <dd className="truncate text-right">{v}</dd>
                  </div>
                ))}
              </dl>
            </CardContent>
          </Card>

          {volumes.length > 0 && (
          <Card>
            <CardHeader><CardTitle>Disks</CardTitle></CardHeader>
            <CardContent className="space-y-4">
              {volumes.map((v) => {
                const pct = Math.round((v.used_gb / v.total_gb) * 100);
                return (
                  <div key={v.mount}>
                    <div className="mb-1.5 flex justify-between text-sm">
                      <span className="font-mono text-xs">{v.mount}</span>
                      <span className="text-muted-foreground text-xs tabular-nums">{v.used_gb} / {v.total_gb} GB</span>
                    </div>
                    <UsageBar value={pct} barClassName="flex-1" />
                  </div>
                );
              })}
            </CardContent>
          </Card>
          )}

          <Card>
            <CardHeader><CardTitle>Recent events</CardTitle></CardHeader>
            <CardContent>
              <ServerEvents events={events} />
            </CardContent>
          </Card>
        </div>
      </div>
    </>
  );
}
