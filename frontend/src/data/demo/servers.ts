import type { DiskVolume, Server, ServerEvent } from "@/types/monitoring";

const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

type Row = [id: string, name: string, region: string, ip: string, os: string, tags: string[],
  cpu: number, mem: number, disk: number, cores: number, memGb: number, diskGb: number, uptimeDays: number, status?: "offline"];

const rows: Row[] = [
  ["srv-01", "api-prod-01", "eu-west-1", "10.0.1.11", "Ubuntu 24.04 LTS", ["production", "api"], 42, 61, 48, 4, 16, 160, 41],
  ["srv-02", "api-prod-02", "eu-west-1", "10.0.1.12", "Ubuntu 24.04 LTS", ["production", "api"], 38, 57, 46, 4, 16, 160, 41],
  ["srv-03", "web-prod-01", "us-east-1", "10.1.1.21", "Ubuntu 24.04 LTS", ["production", "web"], 27, 44, 35, 2, 8, 80, 63],
  ["srv-04", "web-prod-02", "us-east-1", "10.1.1.22", "Ubuntu 24.04 LTS", ["production", "web"], 81, 72, 37, 2, 8, 80, 12],
  ["srv-05", "db-primary", "eu-west-1", "10.0.2.10", "Debian 12", ["production", "database"], 55, 68, 78, 8, 64, 1000, 120],
  ["srv-06", "db-replica-01", "eu-west-1", "10.0.2.11", "Debian 12", ["production", "database"], 31, 69, 74, 8, 64, 1000, 120],
  ["srv-07", "worker-01", "ap-south-1", "10.2.3.31", "Ubuntu 22.04 LTS", ["production", "jobs"], 97, 93, 52, 4, 8, 120, 6],
  ["srv-08", "worker-02", "ap-south-1", "10.2.3.32", "Ubuntu 22.04 LTS", ["production", "jobs"], 46, 52, 49, 4, 8, 120, 6],
  ["srv-09", "cache-01", "us-east-1", "10.1.4.40", "Amazon Linux 2023", ["production", "cache"], 12, 64, 21, 2, 16, 40, 88],
  ["srv-10", "queue-01", "us-east-1", "10.1.4.41", "Amazon Linux 2023", ["production", "queue"], 66, 85, 33, 2, 8, 40, 88],
  ["srv-11", "search-01", "eu-west-1", "10.0.5.50", "Ubuntu 24.04 LTS", ["production", "search"], 35, 58, 61, 4, 32, 500, 19],
  ["srv-12", "staging-01", "eu-west-1", "10.0.9.90", "Ubuntu 24.04 LTS", ["staging"], 9, 33, 28, 2, 4, 80, 3],
];

export const demoServers: Server[] = rows.map(
  ([id, name, region, ip, os, tags, cpu, mem, disk, cores, memGb, diskGb, days, status]) => ({
    id,
    name,
    hostname: `${name}.internal`,
    os,
    agent_version: id === "srv-12" ? "0.3.0" : "0.4.1",
    tags,
    status: status ?? "online",
    last_seen_at: ago(1),
    created_at: ago(60 * 24 * (days + 30)),
    updated_at: ago(60),
    latest: {
      recorded_at: ago(1),
      cpu_percent: cpu,
      memory_percent: mem,
      disk_percent: disk,
      load_1m: Math.round((cpu / 100) * cores * 100) / 100,
      net_in_bytes_per_sec: (cpu * 3 + 40) * 12_500,
      net_out_bytes_per_sec: (cpu * 2 + 25) * 12_500,
    },
    region,
    ip,
    cpu_cores: cores,
    memory_gb: memGb,
    disk_gb: diskGb,
    uptime_seconds: days * 86_400 + 3_600 * 5,
  }),
);

export const demoUptimePercent = 99.94;

export function demoVolumes(s: Server): DiskVolume[] {
  const diskGb = s.disk_gb ?? 80;
  const rootTotal = Math.min(40, diskGb);
  const dataTotal = diskGb - rootTotal;
  const pct = (s.latest?.disk_percent ?? 40) / 100;
  const vols: DiskVolume[] = [{ mount: "/", used_gb: Math.round(rootTotal * Math.min(0.9, pct + 0.08)), total_gb: rootTotal }];
  if (dataTotal > 0) vols.push({ mount: "/var/lib/data", used_gb: Math.round(dataTotal * pct), total_gb: dataTotal });
  return vols;
}

export function demoServerEvents(s: Server): ServerEvent[] {
  const cpu = s.latest?.cpu_percent ?? 0;
  const mem = s.latest?.memory_percent ?? 0;
  const events: ServerEvent[] = [];
  if (cpu >= 90) events.push({ id: `${s.id}-e1`, kind: "incident", severity: "critical", message: `Incident opened: CPU at ${cpu}% for 10 minutes`, at: ago(12) });
  else if (cpu >= 75) events.push({ id: `${s.id}-e1`, kind: "alert", severity: "warning", message: `CPU usage ${cpu}% for 5 minutes`, at: ago(21) });
  if (mem >= 85) events.push({ id: `${s.id}-e2`, kind: "alert", severity: "warning", message: `Memory usage ${mem}%`, at: ago(37) });
  events.push(
    { id: `${s.id}-e3`, kind: "deploy", severity: "info", message: "Agent updated to " + (s.agent_version ?? "latest"), at: ago(60 * 26) },
    { id: `${s.id}-e4`, kind: "status", severity: "info", message: "Server came online after reboot", at: ago(Math.round((s.uptime_seconds ?? 0) / 60)) },
  );
  return events;
}
