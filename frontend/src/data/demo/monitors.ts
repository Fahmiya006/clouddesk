import { seeded } from "@/lib/random";
import type {
  CheckInterval, CheckResult, DailyUptime, Monitor, MonitorStatus, Outage, ResponseTimePoint, TimeRange,
} from "@/types/monitoring";

const MIN = 60_000;
const DAY = 1440;
const ago = (min: number) => new Date(Date.now() - min * MIN).toISOString();

type Seed = {
  id: string;
  name: string;
  url: string;
  interval: CheckInterval;
  status: MonitorStatus;
  baseMs: number;
  // [minutes ago it started, duration in minutes, cause]
  outages: [number, number, string][];
};

const seeds: Seed[] = [
  { id: "mon-01", name: "Marketing website", url: "https://www.clouddesk.io", interval: 60, status: "up", baseMs: 180, outages: [[DAY * 41 + 200, 6, "HTTP 502 Bad Gateway"]] },
  { id: "mon-02", name: "Web app", url: "https://app.clouddesk.io", interval: 60, status: "up", baseMs: 240, outages: [[DAY * 12 + 90, 14, "Connection timed out after 10s"]] },
  { id: "mon-03", name: "Public API", url: "https://api.clouddesk.io/health", interval: 60, status: "up", baseMs: 410, outages: [[64, 48, "HTTP 503 Service Unavailable"], [DAY * 8, 4, "HTTP 503 Service Unavailable"], [DAY * 26, 22, "TLS handshake failed"]] },
  { id: "mon-04", name: "Checkout API", url: "https://api.clouddesk.io/v1/checkout/health", interval: 60, status: "up", baseMs: 320, outages: [[DAY * 3 + 300, 9, "HTTP 500 Internal Server Error"]] },
  { id: "mon-05", name: "Status page", url: "https://status.clouddesk.io", interval: 300, status: "up", baseMs: 95, outages: [] },
  { id: "mon-06", name: "Documentation", url: "https://docs.clouddesk.io", interval: 300, status: "up", baseMs: 130, outages: [[DAY * 55, 35, "DNS lookup failed"]] },
  { id: "mon-07", name: "Customer webhooks", url: "https://hooks.clouddesk.io/health", interval: 60, status: "down", baseMs: 260, outages: [[7, 7, "Connection timed out after 10s"], [DAY * 19, 18, "HTTP 504 Gateway Timeout"]] },
  { id: "mon-08", name: "Blog", url: "https://blog.clouddesk.io", interval: 1800, status: "paused", baseMs: 520, outages: [] },
];

// Percent of time "up" in the last `windowMin` minutes.
function uptimeIn(outages: Seed["outages"], windowMin: number) {
  const down = outages.reduce((sum, [start, dur]) => {
    const s = Math.min(start, windowMin);
    const e = Math.max(start - dur, 0);
    return sum + Math.max(0, s - e);
  }, 0);
  return Math.round((100 - (down / windowMin) * 100) * 100) / 100;
}

function toMonitor(s: Seed): Monitor {
  const rand = seeded(s.id);
  const down = s.status === "down";
  const paused = s.status === "paused";
  return {
    id: s.id,
    name: s.name,
    type: "http",
    url: s.url,
    method: "GET",
    interval_seconds: s.interval,
    timeout_seconds: 10,
    expected_status_codes: [200],
    request_headers: null,
    is_active: !paused,
    current_status: s.status,
    last_checked_at: paused ? ago(DAY * 2) : ago(rand() < 0.5 ? 0.5 : 1),
    next_check_at: ago(-s.interval / 60),
    created_at: ago(DAY * 120),
    updated_at: ago(DAY * 3),
    uptime: { "24h": uptimeIn(s.outages, DAY), "7d": uptimeIn(s.outages, DAY * 7), "30d": uptimeIn(s.outages, DAY * 30) },
    last_response_ms: down ? null : Math.round(s.baseMs * (0.85 + rand() * 0.3)),
    last_status_code: down ? null : 200,
  };
}

export const demoMonitors: Monitor[] = seeds.map(toMonitor);

export function demoOutages(): Outage[] {
  return seeds
    .flatMap((s) =>
      s.outages.map(([start, dur, cause], i) => ({
        id: `${s.id}-o${i}`,
        monitor_id: s.id,
        monitor_name: s.name,
        started_at: ago(start),
        duration_minutes: dur,
        cause,
        ongoing: start - dur <= 0,
      })),
    )
    .sort((a, b) => b.started_at.localeCompare(a.started_at));
}

export function demoDailyUptime(id: string): DailyUptime[] {
  const s = seeds.find((x) => x.id === id)!;
  return Array.from({ length: 90 }, (_, i) => {
    const daysAgo = 89 - i;
    const dayStart = (daysAgo + 1) * DAY; // minutes ago when that day began
    const dayEnd = daysAgo * DAY;
    const downtime = s.outages.reduce((sum, [start, dur]) => {
      const st = Math.min(start, dayStart);
      const en = Math.max(start - dur, dayEnd);
      return sum + Math.max(0, st - en);
    }, 0);
    const date = new Date(Date.now() - daysAgo * DAY * MIN).toISOString().slice(0, 10);
    const tooNew = s.status === "paused" && daysAgo < 2;
    return {
      date,
      uptime_percent: tooNew ? null : Math.round((100 - (downtime / DAY) * 100) * 100) / 100,
      downtime_minutes: Math.round(downtime),
    };
  });
}

export function demoChecks(id: string): CheckResult[] {
  const s = seeds.find((x) => x.id === id)!;
  const rand = seeded(id + "checks");
  const every = s.interval / 60;
  const offset = s.status === "paused" ? DAY * 2 : 0;
  return Array.from({ length: 60 }, (_, i) => {
    const minAgo = offset + i * every + 0.5;
    const failing = s.outages.find(([start, dur]) => minAgo <= start && minAgo >= start - dur);
    const code = failing ? Number(failing[2].match(/HTTP (\d{3})/)?.[1] ?? 0) || null : 200;
    return {
      id: `${id}-c${i}`,
      checked_at: ago(minAgo),
      is_up: !failing,
      status_code: code,
      response_time_ms: failing && !code ? null : Math.round(s.baseMs * (0.7 + rand() * 0.6) * (failing ? 2.5 : 1)),
      error: failing ? failing[2] : null,
    };
  });
}

const days = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"];

export function demoResponseTimes(id: string): Record<TimeRange, ResponseTimePoint[]> {
  const s = seeds.find((x) => x.id === id)!;
  const make = (n: number, label: (i: number) => string, key: string) => {
    const rand = seeded(id + key);
    return Array.from({ length: n }, (_, i) => {
      const wave = 1 + 0.18 * Math.sin((i / n) * Math.PI * 2 - 1);
      const avg = Math.round(s.baseMs * wave * (0.9 + rand() * 0.2));
      return { time: label(i), avg_ms: avg, p95_ms: Math.round(avg * (1.4 + rand() * 0.5)) };
    });
  };
  return {
    "1h": make(12, (i) => `${String(i * 5).padStart(2, "0")}m`, "1h"),
    "24h": make(24, (i) => `${String(i).padStart(2, "0")}:00`, "24h"),
    "7d": make(28, (i) => `${days[Math.floor(i / 4)]} ${String((i % 4) * 6).padStart(2, "0")}h`, "7d"),
  };
}
