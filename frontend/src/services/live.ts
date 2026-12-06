import "server-only";
import { connection } from "next/server";
import { getCurrentOrg, getMe, orgGet, orgGetOrNull, qs } from "@/lib/api/server";
import { redactAttributes, redactText } from "@/lib/redact";
import type {
  AlertEvent, AlertRule, AnalyticsData, Billing, CheckResult, DailyServerMetrics, DailyUptime, DashboardData,
  HistoricIncident, IncidentRecord, IncidentTimelineEvent, LogRecord, Member, MetricPoint, MetricsSnapshot,
  Monitor, MonitorDetail, Outage, ResponseTimePoint, Server, ServerDetail, ServerEvent, Settings, TimeRange,
} from "@/types/monitoring";
import { serverHealth } from "@/lib/health";

// Real-backend versions of every service function.
// Each one calls the FastAPI endpoints and reshapes the answer into the
// same UI types the demo data uses, so pages don't know the difference.

type Page<T> = { items: T[]; next_cursor: string | number | null; has_more: boolean };
type ApiServer = Omit<Server, "latest">;
type ApiMonitor = Omit<Monitor, "uptime" | "last_response_ms" | "last_status_code">;
type ApiRule = Omit<AlertRule, "target_name">;
type ApiAlert = Omit<AlertEvent, "rule_name" | "target_name">;
type ApiIncident = Omit<IncidentRecord, "target_name">;
type Series = { from: string; to: string; bucket_seconds: number; series: Record<string, { t: string; v: number | null }[]> };
type RtPoint = { t: string; avg_response_ms: number | null; checks: number; failures: number };
type InfraRow = {
  server_id: string; samples: number;
  cpu_percent_avg: number | null; memory_percent_avg: number | null; disk_percent_avg: number | null; load_1m_avg: number | null;
  net_in_bytes_per_sec_avg: number | null; net_out_bytes_per_sec_avg: number | null;
};
type UptimeRow = { monitor_id: string; checks: number; uptime_percent: number | null; avg_response_ms: number | null };

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const ago = (ms: number) => new Date(Date.now() - ms).toISOString();
const round = (v: number, d = 1) => Math.round(v * 10 ** d) / 10 ** d;
const mbps = (bytesPerSec: number | null | undefined) => round(((bytesPerSec ?? 0) * 8) / 1_000_000, 2);

// Fetches every page of a list endpoint (cursor pagination), up to `max` items.
async function all<T>(path: string, params: Record<string, string | number | undefined | string[]> = {}, max = 500): Promise<T[]> {
  const out: T[] = [];
  let cursor: string | number | null = null;
  do {
    const page: Page<T> = await orgGet<Page<T>>(`${path}${qs({ ...params, limit: 100, cursor: cursor ?? undefined })}`);
    out.push(...page.items);
    cursor = page.has_more ? page.next_cursor : null;
  } while (cursor !== null && out.length < max);
  return out;
}

// Chart labels. Times are shown in UTC because the page is rendered on the server.
function label(t: string, range: TimeRange) {
  const d = new Date(t);
  if (range === "7d") return d.toLocaleString("en-US", { weekday: "short", hour: "2-digit", hour12: false, timeZone: "UTC" }) + "h";
  return d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });
}

// ---------- Servers ----------

const METRICS = "cpu_percent,memory_percent,disk_percent,net_in_bytes_per_sec,net_out_bytes_per_sec";

type RawPoint = { t: string; cpu: number | null; mem: number | null; disk: number | null; nin: number | null; nout: number | null };

function mergeSeries(s: Series): RawPoint[] {
  const map = new Map<string, RawPoint>();
  const keys: Record<string, keyof Omit<RawPoint, "t">> = {
    cpu_percent: "cpu", memory_percent: "mem", disk_percent: "disk", net_in_bytes_per_sec: "nin", net_out_bytes_per_sec: "nout",
  };
  for (const [metric, points] of Object.entries(s.series)) {
    const k = keys[metric];
    if (!k) continue;
    for (const p of points) {
      const row = map.get(p.t) ?? { t: p.t, cpu: null, mem: null, disk: null, nin: null, nout: null };
      row[k] = p.v;
      map.set(p.t, row);
    }
  }
  return [...map.values()].sort((a, b) => a.t.localeCompare(b.t));
}

const toPoint = (r: RawPoint, range: TimeRange): MetricPoint => ({
  time: label(r.t, range),
  cpuAvg: round(r.cpu ?? 0),
  memory: round(r.mem ?? 0),
  disk: r.disk === null ? undefined : round(r.disk),
  netIn: mbps(r.nin),
  netOut: mbps(r.nout),
});

const RANGES: TimeRange[] = ["1h", "24h", "7d"];

const SPAN: Record<TimeRange, number> = { "1h": HOUR, "24h": DAY, "7d": 7 * DAY };

// `end` is passed in so several servers share the same bucket times and can be merged.
async function serverRaw(id: string, range: TimeRange, end = new Date()) {
  const from = new Date(end.getTime() - SPAN[range]).toISOString();
  return mergeSeries(await orgGet<Series>(`/servers/${id}/metrics${qs({ from, to: end.toISOString(), metrics: METRICS })}`));
}

// Averages over the last 10 minutes = "current" values for each server.
async function latestSnapshots(): Promise<Map<string, MetricsSnapshot>> {
  const rows = await all<InfraRow>("/reports/infrastructure", { from: ago(10 * 60_000), to: new Date().toISOString() });
  const at = new Date().toISOString();
  return new Map(
    rows.filter((r) => r.samples > 0).map((r) => [r.server_id, {
      recorded_at: at,
      cpu_percent: round(r.cpu_percent_avg ?? 0),
      memory_percent: round(r.memory_percent_avg ?? 0),
      disk_percent: round(r.disk_percent_avg ?? 0),
      load_1m: round(r.load_1m_avg ?? 0, 2),
      net_in_bytes_per_sec: Math.round(r.net_in_bytes_per_sec_avg ?? 0),
      net_out_bytes_per_sec: Math.round(r.net_out_bytes_per_sec_avg ?? 0),
    }]),
  );
}

export async function servers(): Promise<Server[]> {
  await connection(); // always fresh data, rendered per request
  const [list, latest] = await Promise.all([all<ApiServer>("/servers"), latestSnapshots()]);
  return list.map((s) => ({ ...s, latest: s.status === "offline" ? null : latest.get(s.id) ?? null }));
}

export async function server(id: string): Promise<ServerDetail | null> {
  await connection(); // always fresh data, rendered per request
  const s = await orgGetOrNull<ApiServer>(`/servers/${id}`);
  if (!s) return null;
  const [latest, incidents, ...series] = await Promise.all([latestSnapshots(), incidentsRaw(), ...RANGES.map((r) => serverRaw(id, r))]);
  const full: Server = { ...s, latest: s.status === "offline" ? null : latest.get(id) ?? null };
  const events: ServerEvent[] = incidents
    .filter((i) => i.server_id === id)
    .slice(0, 10)
    .map((i) => ({ id: i.id, kind: "incident", severity: i.severity, message: `#${i.number} ${i.title} (${i.status})`, at: i.created_at }));
  return {
    server: full,
    health: serverHealth(full),
    metrics: Object.fromEntries(RANGES.map((r, i) => [r, series[i].map((p) => toPoint(p, r))])) as Record<TimeRange, MetricPoint[]>,
    volumes: [], // the agent reports one disk percentage, not per-volume sizes
    events,
  };
}

// Fleet-wide charts: CPU and memory averaged over servers, network summed.
async function fleetMetrics(list: ApiServer[]): Promise<Record<TimeRange, MetricPoint[]>> {
  const out = {} as Record<TimeRange, MetricPoint[]>;
  const ids = list.slice(0, 20).map((s) => s.id); // keep the dashboard quick on big fleets
  const end = new Date(Math.floor(Date.now() / 60_000) * 60_000); // whole minute, same for every server
  for (const range of RANGES) {
    const per = await Promise.all(ids.map((id) => serverRaw(id, range, end).catch(() => [] as RawPoint[])));
    const byT = new Map<string, RawPoint[]>();
    per.flat().forEach((p) => byT.set(p.t, [...(byT.get(p.t) ?? []), p]));
    const avg = (xs: (number | null)[]) => {
      const v = xs.filter((x): x is number => x !== null);
      return v.length ? v.reduce((a, b) => a + b, 0) / v.length : null;
    };
    const sum = (xs: (number | null)[]) => xs.reduce<number>((a, b) => a + (b ?? 0), 0);
    out[range] = [...byT.entries()]
      .sort(([a], [b]) => a.localeCompare(b))
      .map(([t, ps]) => toPoint({ t, cpu: avg(ps.map((p) => p.cpu)), mem: avg(ps.map((p) => p.mem)), disk: avg(ps.map((p) => p.disk)), nin: sum(ps.map((p) => p.nin)), nout: sum(ps.map((p) => p.nout)) }, range));
  }
  return out;
}

// ---------- Monitors ----------

async function uptimeReport(ms: number) {
  const rows = await all<UptimeRow>("/reports/uptime", { from: ago(ms), to: new Date().toISOString() });
  return new Map(rows.map((r) => [r.monitor_id, r.checks > 0 ? r.uptime_percent : null]));
}

async function lastCheck(id: string) {
  const page = await orgGet<Page<CheckResult>>(`/monitors/${id}/results?limit=1`).catch(() => null);
  return page?.items[0] ?? null;
}

async function enrich(list: ApiMonitor[]): Promise<Monitor[]> {
  const [d1, d7, d30, last] = await Promise.all([
    uptimeReport(DAY), uptimeReport(7 * DAY), uptimeReport(30 * DAY), Promise.all(list.map((m) => lastCheck(m.id))),
  ]);
  return list.map((m, i) => ({
    ...m,
    current_status: m.is_active ? m.current_status : "paused",
    uptime: { "24h": d1.get(m.id) ?? null, "7d": d7.get(m.id) ?? null, "30d": d30.get(m.id) ?? null },
    last_response_ms: last[i]?.response_time_ms ?? null,
    last_status_code: last[i]?.status_code ?? null,
  }));
}

export async function monitors(): Promise<Monitor[]> {
  await connection(); // always fresh data, rendered per request
  return enrich(await all<ApiMonitor>("/monitors"));
}

// 30 days of 6-hour buckets -> one row per day, padded to 90 days (older days unknown).
async function dailyUptime(id: string): Promise<{ daily: DailyUptime[]; perDayMs: Map<string, number> }> {
  const res = await orgGet<{ points: RtPoint[]; bucket_seconds: number }>(`/monitors/${id}/response-times?range=30d`);
  const days = new Map<string, { checks: number; failures: number; msSum: number; msN: number }>();
  for (const p of res.points) {
    const day = p.t.slice(0, 10);
    const d = days.get(day) ?? { checks: 0, failures: 0, msSum: 0, msN: 0 };
    d.checks += p.checks;
    d.failures += p.failures;
    if (p.avg_response_ms !== null) {
      d.msSum += p.avg_response_ms * (p.checks - p.failures || 1);
      d.msN += p.checks - p.failures || 1;
    }
    days.set(day, d);
  }
  const daily: DailyUptime[] = [];
  for (let i = 89; i >= 0; i--) {
    const date = new Date(Date.now() - i * DAY).toISOString().slice(0, 10);
    const d = days.get(date);
    daily.push(
      d && d.checks > 0
        ? { date, uptime_percent: round(((d.checks - d.failures) / d.checks) * 100, 2), downtime_minutes: Math.round((d.failures / d.checks) * 1440) }
        : { date, uptime_percent: null, downtime_minutes: 0 },
    );
  }
  const perDayMs = new Map([...days].filter(([, d]) => d.msN > 0).map(([day, d]) => [day, Math.round(d.msSum / d.msN)]));
  return { daily, perDayMs };
}

function toOutage(i: ApiIncident, name: string): Outage {
  const end = i.resolved_at ? new Date(i.resolved_at).getTime() : Date.now();
  return {
    id: i.id, monitor_id: i.monitor_id ?? "", monitor_name: name, started_at: i.created_at,
    duration_minutes: Math.max(1, Math.round((end - new Date(i.created_at).getTime()) / 60_000)),
    cause: i.title, ongoing: i.status !== "resolved",
  };
}

export async function monitor(id: string): Promise<MonitorDetail | null> {
  await connection(); // always fresh data, rendered per request
  const m = await orgGetOrNull<ApiMonitor>(`/monitors/${id}`);
  if (!m) return null;
  const rt = (range: TimeRange) =>
    orgGet<{ points: RtPoint[] }>(`/monitors/${id}/response-times?range=${range}`).then((r) =>
      r.points.map<ResponseTimePoint>((p) => ({ time: label(p.t, range), avg_ms: p.avg_response_ms === null ? null : Math.round(p.avg_response_ms) })),
    );
  const [[full], rts, { daily }, checks, incidents] = await Promise.all([
    enrich([m]),
    Promise.all(RANGES.map(rt)),
    dailyUptime(id),
    orgGet<Page<CheckResult>>(`/monitors/${id}/results?limit=100`).then((p) => p.items),
    incidentsRaw(),
  ]);
  return {
    monitor: full,
    responseTimes: Object.fromEntries(RANGES.map((r, i) => [r, rts[i]])) as Record<TimeRange, ResponseTimePoint[]>,
    daily,
    checks,
    outages: incidents.filter((i) => i.monitor_id === id).map((i) => toOutage(i, m.name)),
  };
}

export async function uptimeOverview() {
  await connection(); // always fresh data, rendered per request
  const [list, incidents] = await Promise.all([monitors(), incidentsRaw()]);
  const dailies = await Promise.all(list.map((m) => dailyUptime(m.id).then((d) => d.daily).catch(() => [] as DailyUptime[])));
  const names = new Map(list.map((m) => [m.id, m.name]));
  const outages = incidents.filter((i) => i.monitor_id && names.has(i.monitor_id)).map((i) => toOutage(i, names.get(i.monitor_id!)!));
  const monthAgo = Date.now() - 30 * DAY;
  return {
    monitors: list,
    daily: Object.fromEntries(list.map((m, i) => [m.id, dailies[i]])),
    outages,
    outagesLast30: outages.filter((o) => new Date(o.started_at).getTime() > monthAgo),
  };
}

// ---------- Alerts and incidents ----------

const incidentsRaw = () => orgGet<ApiIncident[]>("/incidents");

async function targetNames() {
  const [s, m] = await Promise.all([all<ApiServer>("/servers"), all<ApiMonitor>("/monitors")]);
  return {
    servers: s.map((x) => ({ id: x.id, name: x.name })),
    monitors: m.map((x) => ({ id: x.id, name: x.name })),
    name: new Map([...s, ...m].map((x) => [x.id, x.name])),
  };
}

const nameOf = (names: Map<string, string>, x: { server_id: string | null; monitor_id: string | null }) =>
  names.get(x.server_id ?? x.monitor_id ?? "") ?? "Deleted target";

function withNames(alerts: ApiAlert[], rules: ApiRule[], names: Map<string, string>): AlertEvent[] {
  const byId = new Map(rules.map((r) => [r.id, r]));
  return alerts.map((a) => {
    const r = byId.get(a.rule_id);
    return { ...a, rule_name: r?.name ?? "Deleted rule", target_name: r ? nameOf(names, r) : "–" };
  });
}

export async function alertsPage() {
  await connection(); // always fresh data, rendered per request
  const [rules, alerts, t] = await Promise.all([all<ApiRule>("/alert-rules"), all<ApiAlert>("/alerts"), targetNames()]);
  return {
    rules: rules.map((r) => ({ ...r, target_name: nameOf(t.name, r) })),
    alerts: withNames(alerts, rules, t.name),
    servers: t.servers,
    monitors: t.monitors,
  };
}

export async function incidents(): Promise<IncidentRecord[]> {
  await connection(); // always fresh data, rendered per request
  const [list, t] = await Promise.all([incidentsRaw(), targetNames()]);
  return list.map((i) => ({ ...i, target_name: nameOf(t.name, i) }));
}

const EVENT_TYPES: Record<string, IncidentTimelineEvent["type"]> = {
  created: "opened", reopened: "opened", alert_fired: "alert_added", alert_resolved: "comment",
  acknowledged: "acknowledged", resolved: "resolved", notified: "notified",
};

export async function incident(id: string) {
  await connection(); // always fresh data, rendered per request
  const detail = await orgGetOrNull<ApiIncident & { alerts: ApiAlert[]; trigger_alert_id?: string | null }>(`/incidents/${id}`);
  if (!detail) return null;
  const [events, rules, t, members] = await Promise.all([
    orgGet<(Omit<IncidentTimelineEvent, "type" | "actor_name"> & { type: string })[]>(`/incidents/${id}/events`),
    all<ApiRule>("/alert-rules"),
    targetNames(),
    orgGet<Member[]>("/members").catch(() => [] as Member[]),
  ]);
  const people = new Map(members.map((m) => [m.user_id, m.full_name]));
  const { alerts, trigger_alert_id, ...inc } = detail;
  return {
    triggerAlertId: trigger_alert_id ?? null,
    incident: { ...inc, target_name: nameOf(t.name, inc) },
    alerts: withNames(alerts, rules, t.name),
    events: events.map((e) => ({
      ...e,
      type: EVENT_TYPES[e.type] ?? "comment",
      body: e.type === "alert_resolved" ? `Alert recovered. ${e.body ?? ""}`.trim() : e.body,
      actor_name: e.actor_user_id ? people.get(e.actor_user_id) ?? "A teammate" : null,
    })),
  };
}

// ---------- Dashboard ----------

export async function dashboard(): Promise<DashboardData> {
  await connection(); // always fresh data, rendered per request
  const [overview, list, rules, alerts, incs, apps] = await Promise.all([
    orgGet<{ uptime_24h_percent: number | null }>("/overview"),
    servers(),
    all<ApiRule>("/alert-rules"),
    orgGet<Page<ApiAlert>>("/alerts?limit=5").then((p) => p.items),
    incidents(),
    monitors(),
  ]);
  const names = new Map<string, string>([...list, ...apps].map((x) => [x.id, x.name]));
  const health = list.map(serverHealth);
  const count = (h: string) => health.filter((x) => x === h).length;
  return {
    summary: {
      totalServers: list.length,
      healthy: count("healthy"),
      warning: count("warning"),
      critical: count("critical") + count("offline"),
      offline: count("offline"),
      uptimePercent: overview.uptime_24h_percent ?? 100,
      uptimeLabel: "Applications, last 24 hours",
      regions: 0,
    },
    metrics: await fleetMetrics(list),
    incidents: incs,
    alerts: withNames(alerts, rules, names),
    applications: apps,
  };
}

// ---------- Logs ----------

type ApiLog = {
  id: number; created_at: string; level: LogRecord["level"]; source: string; message: string;
  context: Record<string, unknown> | null; server_id: string | null; monitor_id: string | null;
};

export async function logs(): Promise<LogRecord[]> {
  await connection(); // always fresh data, rendered per request
  const [rows, t] = await Promise.all([
    all<ApiLog>("/logs", { from: ago(7 * DAY), to: new Date().toISOString() }, 1000),
    targetNames(),
  ]);
  return rows.map((l) => {
    const attrs: LogRecord["attributes"] = {};
    for (const [k, v] of Object.entries(l.context ?? {})) {
      attrs[k] = v === null || ["string", "number", "boolean"].includes(typeof v) ? (v as string | number | boolean | null) : JSON.stringify(v);
    }
    const rid = typeof attrs.request_id === "string" ? attrs.request_id : null;
    delete attrs.request_id;
    return {
      id: String(l.id),
      timestamp: l.created_at,
      level: l.level,
      service: l.source,
      host: nameOf(t.name, l) === "Deleted target" ? "–" : nameOf(t.name, l),
      message: redactText(l.message),
      request_id: rid,
      attributes: redactAttributes(attrs),
    };
  });
}

// ---------- Analytics ----------

export async function analytics(): Promise<AnalyticsData> {
  await connection(); // always fresh data, rendered per request
  // Start at midnight UTC so the 12-hour buckets line up with calendar days.
  const to = new Date().toISOString();
  const from = new Date(Math.floor((Date.now() - 89 * DAY) / DAY) * DAY).toISOString();
  const [srv, mons, incs] = await Promise.all([all<ApiServer>("/servers"), all<ApiMonitor>("/monitors"), incidents()]);

  const serverDaily: DailyServerMetrics[] = [];
  await Promise.all(srv.map(async (s) => {
    const raw = mergeSeries(await orgGet<Series>(`/servers/${s.id}/metrics${qs({ from, to, metrics: METRICS })}`).catch(() => ({ series: {} }) as Series));
    const days = new Map<string, RawPoint[]>();
    raw.forEach((p) => days.set(p.t.slice(0, 10), [...(days.get(p.t.slice(0, 10)) ?? []), p]));
    for (const [date, ps] of days) {
      const avg = (k: keyof Omit<RawPoint, "t">) => {
        const v = ps.map((p) => p[k]).filter((x): x is number => x !== null);
        return v.length ? v.reduce((a, b) => a + b, 0) / v.length : 0;
      };
      const cpuMax = Math.max(...ps.map((p) => p.cpu ?? 0));
      serverDaily.push({
        date, server_id: s.id, cpu_avg: round(avg("cpu")), cpu_p95: round(cpuMax), memory_avg: round(avg("mem")),
        disk_avg: round(avg("disk")), net_in_mbps: mbps(avg("nin")), net_out_mbps: mbps(avg("nout")),
      });
    }
  }));
  serverDaily.sort((a, b) => a.date.localeCompare(b.date));

  const perMonitor = await Promise.all(mons.map((m) => dailyUptime(m.id).catch(() => ({ daily: [] as DailyUptime[], perDayMs: new Map<string, number>() }))));
  const appDaily = mons.flatMap((m, i) => [...perMonitor[i].perDayMs].map(([date, avg_ms]) => ({ date, monitor_id: m.id, avg_ms })));
  appDaily.sort((a, b) => a.date.localeCompare(b.date));

  const history: HistoricIncident[] = incs.map((i) => ({
    id: i.id, title: i.title, severity: i.severity, source: i.target_name, opened_at: i.created_at, resolved_at: i.resolved_at,
    minutes_to_resolve: i.resolved_at ? Math.round((new Date(i.resolved_at).getTime() - new Date(i.created_at).getTime()) / 60_000) : null,
  }));

  return {
    asOf: to.slice(0, 10),
    servers: srv.map((s) => ({ id: s.id, name: s.name })),
    monitors: mons.map((m) => ({ id: m.id, name: m.name })),
    serverDaily,
    appDaily,
    uptimeDaily: Object.fromEntries(mons.map((m, i) => [m.id, perMonitor[i].daily])),
    incidents: history,
  };
}

// ---------- Team and settings ----------

export async function members() {
  await connection(); // always fresh data, rendered per request
  return orgGet<Member[]>("/members").then((list) => list.map((m) => ({ ...m, status: "active" as const, last_active_at: null })));
}

export async function teamContext() {
  await connection(); // always fresh data, rendered per request
  const org = await getCurrentOrg();
  return { myRole: org.role, orgName: org.name };
}

export async function settings(): Promise<Settings> {
  await connection(); // always fresh data, rendered per request
  const [me, org] = await Promise.all([getMe(), getCurrentOrg()]);
  const full = await orgGet<{ id: string; name: string; slug: string; plan: string }>("");
  return {
    profile: { full_name: me.full_name, email: me.email, timezone: "UTC" },
    organization: { id: full.id, name: full.name, slug: full.slug, plan: full.plan },
    notifications: { email: true, slack_webhook_set: false, daily_summary: false, notify_on: "critical" },
    api_keys: [],
    my_role: org.role,
  };
}

export async function billing(): Promise<Billing> {
  await connection(); // always fresh data, rendered per request
  return orgGet<Billing>("/billing");
}
