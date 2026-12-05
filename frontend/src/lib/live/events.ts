// Shapes of the events sent by GET /api/v1/orgs/{org}/live (see backend app/modules/live).

export type LivePoint = {
  recorded_at: string;
  cpu_percent: number;
  memory_percent: number;
  disk_percent: number | null;
  load_1m?: number | null;
  net_in_bytes_per_sec: number | null;
  net_out_bytes_per_sec: number | null;
};

export type LiveEvent =
  | { type: "hello"; org_id: string; at: string; transport: "redis" | "memory" | "demo" }
  | { type: "metrics"; org_id: string; at: string; server_id: string; server_name: string; status: string; point: LivePoint }
  | { type: "server_status"; org_id: string; at: string; server_id: string; server_name: string; status: string }
  | {
      type: "alert"; org_id: string; at: string; alert_id: string; rule_id: string; rule_name: string;
      status: "firing" | "resolved"; severity: "info" | "warning" | "critical"; message: string;
      value: number | null; server_id: string | null; monitor_id: string | null; incident_id: string | null;
      started_at: string; resolved_at: string | null;
    }
  | { type: "monitor"; org_id: string; at: string; monitor_id: string; monitor_name: string; status: string; previous_status: string; response_time_ms: number | null }
  | { type: "revoked"; org_id: string; at: string };

export type LiveStatus = "connecting" | "live" | "reconnecting" | "offline" | "demo";
