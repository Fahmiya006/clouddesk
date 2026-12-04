import { seeded } from "@/lib/random";
import type { LogLevel, LogRecord } from "@/types/monitoring";

type Template = { level: LogLevel; service: string; host: string; msg: string; attrs: () => LogRecord["attributes"] };

// Some templates deliberately contain secrets/emails, to show that redaction works.
const templates = (r: () => number): Template[] => [
  { level: "info", service: "api", host: "api-prod-01", msg: "GET /api/v1/orgs/acme/servers 200", attrs: () => ({ method: "GET", path: "/api/v1/orgs/acme/servers", status: 200, duration_ms: Math.round(20 + r() * 80) }) },
  { level: "info", service: "api", host: "api-prod-02", msg: "POST /api/v1/auth/login 200", attrs: () => ({ method: "POST", path: "/api/v1/auth/login", status: 200, email: "dana@acme.io", password: "hunter2!" }) },
  { level: "warning", service: "api", host: "api-prod-01", msg: "Slow request: GET /api/v1/orgs/acme/monitors took 1.4s", attrs: () => ({ method: "GET", status: 200, duration_ms: 1400 + Math.round(r() * 400) }) },
  { level: "error", service: "api", host: "api-prod-02", msg: "Upstream returned 503 for /v1/checkout", attrs: () => ({ upstream: "checkout-svc", status: 503, retry: true }) },
  { level: "info", service: "worker", host: "worker-01", msg: "Ran 42 uptime checks in 3.1s", attrs: () => ({ checks: 42, failed: Math.round(r() * 2), duration_ms: 3100 }) },
  { level: "warning", service: "worker", host: "worker-01", msg: "Check failed: https://hooks.clouddesk.io/health timed out after 10s", attrs: () => ({ monitor_id: "mon-07", attempt: 1 + Math.round(r() * 2), timeout_s: 10 }) },
  { level: "critical", service: "worker", host: "worker-01", msg: "CPU above 95% for 10 minutes, jobs are queueing", attrs: () => ({ cpu_percent: 97, queue_depth: 1200 + Math.round(r() * 300) }) },
  { level: "error", service: "worker", host: "worker-02", msg: "Webhook delivery failed with Authorization: Bearer sk_live_9f8a7b6c5d4e3f2a1b", attrs: () => ({ channel: "slack", status: 401, authorization: "Bearer sk_live_9f8a7b6c5d4e3f2a1b" }) },
  { level: "info", service: "ingest", host: "api-prod-01", msg: "Accepted metrics batch (100 points)", attrs: () => ({ server_id: "srv-0" + (1 + Math.floor(r() * 9)), points: 100, bytes: 18000 + Math.round(r() * 9000) }) },
  { level: "warning", service: "ingest", host: "api-prod-02", msg: "Rejected batch: agent key cd_agent_a8F3kL92mQ is revoked", attrs: () => ({ reason: "revoked_key", api_key: "cd_agent_a8F3kL92mQ" }) },
  { level: "debug", service: "scheduler", host: "worker-02", msg: "Dispatcher picked 18 due monitors", attrs: () => ({ due: 18, lag_ms: Math.round(r() * 300) }) },
  { level: "info", service: "auth", host: "api-prod-01", msg: "Password reset email sent to sam.lee@example.com", attrs: () => ({ user_id: "usr_" + Math.floor(r() * 9000 + 1000), token: "rst_7Hq2LmN0pQ" }) },
  { level: "error", service: "db", host: "db-primary", msg: "Replication lag 34s on db-replica-01", attrs: () => ({ replica: "db-replica-01", lag_s: 30 + Math.round(r() * 10) }) },
  { level: "info", service: "web", host: "web-prod-01", msg: "Built page /dashboard in 84ms", attrs: () => ({ route: "/dashboard", duration_ms: 60 + Math.round(r() * 60) }) },
];

const weights: Record<LogLevel, number> = { debug: 2, info: 10, warning: 3, error: 2, critical: 0.4 };

// 600 log lines over the last 7 days, newest first.
export function demoLogs(): LogRecord[] {
  const r = seeded("logs");
  const list = templates(r);
  const weighted = list.flatMap((t) => Array(Math.max(1, Math.round(weights[t.level] * 2))).fill(t) as Template[]);
  let minutesAgo = 0;
  return Array.from({ length: 600 }, (_, i) => {
    minutesAgo += r() * (i < 120 ? 1.5 : 25); // busier recently
    const t = weighted[Math.floor(r() * weighted.length)];
    const rid = r() < 0.75 ? `req_${Math.floor(r() * 0xffffff).toString(16).padStart(6, "0")}` : null;
    return {
      id: `log-${i}`,
      timestamp: new Date(Date.now() - minutesAgo * 60_000).toISOString(),
      level: t.level,
      service: t.service,
      host: t.host,
      message: t.msg,
      request_id: rid,
      attributes: t.attrs(),
    };
  });
}
