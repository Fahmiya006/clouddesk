// Shapes of the data the UI works with. When the FastAPI backend is ready,
// these should match its responses (later we can generate them from OpenAPI).

export type Health = "healthy" | "warning" | "critical";
export type TimeRange = "1h" | "24h" | "7d";

// ---- Servers (fields match the backend's ServerOut, plus the latest metrics snapshot) ----
export type ServerStatus = "pending" | "online" | "offline";

export type MetricsSnapshot = {
  recorded_at: string;
  cpu_percent: number;
  memory_percent: number;
  disk_percent: number;
  load_1m: number;
  net_in_bytes_per_sec: number;
  net_out_bytes_per_sec: number;
};

export type Server = {
  id: string;
  name: string;
  hostname: string | null;
  os: string | null;
  agent_version: string | null;
  tags: string[];
  status: ServerStatus;
  last_seen_at: string | null;
  created_at: string;
  updated_at: string;
  latest: MetricsSnapshot | null;
  // Extras the demo shows; the real agent doesn't report these yet, so they may be missing
  region?: string;
  ip?: string;
  cpu_cores?: number;
  memory_gb?: number;
  disk_gb?: number;
  uptime_seconds?: number;
};

export type DiskVolume = { mount: string; used_gb: number; total_gb: number };

export type ServerEvent = {
  id: string;
  kind: "alert" | "incident" | "status" | "deploy";
  severity: AlertSeverity;
  message: string;
  at: string;
};

export type ServerDetail = {
  server: Server;
  health: Health | "offline";
  metrics: Record<TimeRange, MetricPoint[]>;
  volumes: DiskVolume[];
  events: ServerEvent[];
};

export type MetricPoint = {
  time: string; // label for the x-axis
  cpuAvg: number;
  cpuPeak?: number; // demo only (the API returns averages)
  memory: number;
  netIn: number; // Mbps
  netOut: number; // Mbps
  disk?: number; // percent
};

export type DashboardSummary = {
  totalServers: number;
  healthy: number;
  warning: number;
  critical: number;
  uptimePercent: number;
  regions: number; // 0 when unknown (the real agent doesn't report regions)
  offline?: number;
  uptimeLabel?: string;
};

export type DashboardData = {
  summary: DashboardSummary;
  metrics: Record<TimeRange, MetricPoint[]>;
  incidents: IncidentRecord[];
  alerts: AlertEvent[];
  applications: Monitor[];
};

// ---- Applications / uptime monitors (fields match the backend's MonitorOut) ----
export type MonitorStatus = "pending" | "up" | "down" | "paused";
export type CheckInterval = 60 | 300 | 600 | 1800;

export type Monitor = {
  id: string;
  name: string;
  type: "http";
  url: string;
  method: "GET" | "HEAD";
  interval_seconds: CheckInterval;
  timeout_seconds: number;
  expected_status_codes: number[];
  request_headers: Record<string, string> | null;
  is_active: boolean;
  current_status: MonitorStatus;
  last_checked_at: string | null;
  next_check_at: string;
  created_at: string;
  updated_at: string;
  // Summary values the list endpoint will add once check results exist
  uptime: { "24h": number | null; "7d": number | null; "30d": number | null }; // null = no checks yet
  last_response_ms: number | null;
  last_status_code: number | null;
};

export type MonitorCreate = {
  name: string;
  url: string;
  method: "GET" | "HEAD";
  interval_seconds: CheckInterval;
  timeout_seconds: number;
  expected_status_codes: number[];
};

export type CheckResult = {
  id: string;
  checked_at: string;
  is_up: boolean;
  status_code: number | null;
  response_time_ms: number | null;
  error: string | null;
};

export type ResponseTimePoint = { time: string; avg_ms: number | null; p95_ms?: number };

export type DailyUptime = { date: string; uptime_percent: number | null; downtime_minutes: number };

export type Outage = {
  id: string;
  monitor_id: string;
  monitor_name: string;
  started_at: string;
  duration_minutes: number;
  cause: string;
  ongoing: boolean;
};

export type MonitorDetail = {
  monitor: Monitor;
  responseTimes: Record<TimeRange, ResponseTimePoint[]>;
  daily: DailyUptime[]; // last 90 days, oldest first
  checks: CheckResult[]; // newest first
  outages: Outage[];
};

// ---- Analytics ----
export type DailyServerMetrics = {
  date: string; // YYYY-MM-DD
  server_id: string;
  cpu_avg: number;
  cpu_p95: number;
  memory_avg: number;
  disk_avg: number;
  net_in_mbps: number;
  net_out_mbps: number;
};

export type DailyAppResponse = { date: string; monitor_id: string; avg_ms: number };

export type HistoricIncident = {
  id: string;
  title: string;
  severity: AlertSeverity;
  source: string;
  opened_at: string;
  resolved_at: string | null;
  minutes_to_resolve: number | null;
};

export type AnalyticsData = {
  asOf: string; // YYYY-MM-DD, the last day of the report (set by the server)
  servers: { id: string; name: string }[];
  monitors: { id: string; name: string }[];
  serverDaily: DailyServerMetrics[];
  appDaily: DailyAppResponse[];
  uptimeDaily: Record<string, DailyUptime[]>;
  incidents: HistoricIncident[];
};

// ---- Logs ----
export type LogLevel = "debug" | "info" | "warning" | "error" | "critical";

export type LogRecord = {
  id: string;
  timestamp: string;
  level: LogLevel;
  service: string;
  host: string;
  message: string;
  request_id: string | null;
  attributes: Record<string, string | number | boolean | null>;
};

// ---- Alerts and incidents (fields match the backend's AlertRuleOut / AlertOut / IncidentOut) ----
export type AlertSeverity = "info" | "warning" | "critical";
export type RuleMetric = "cpu_percent" | "memory_percent" | "disk_percent" | "server_offline" | "status_down" | "response_time_ms";
export type RuleOperator = "gt" | "gte" | "lt" | "lte";

export type AlertRule = {
  id: string;
  name: string;
  target_type: "server" | "monitor";
  monitor_id: string | null;
  server_id: string | null;
  metric: RuleMetric;
  operator: RuleOperator;
  threshold: number | null;
  aggregation: "avg" | "max" | "min" | "last";
  window_seconds: number;
  for_seconds: number;
  severity: AlertSeverity;
  is_enabled: boolean;
  muted_until: string | null;
  state: "ok" | "pending" | "firing";
  state_changed_at: string | null;
  last_evaluated_at: string | null;
  last_value: number | null;
  created_at: string;
  updated_at: string;
  target_name: string; // demo extra: the server or app name
};

export type AlertEvent = {
  id: string;
  rule_id: string;
  incident_id: string | null;
  status: "firing" | "resolved";
  severity: AlertSeverity;
  triggered_value: number | null;
  message: string;
  started_at: string;
  resolved_at: string | null;
  rule_name: string; // demo extra
  target_name: string; // demo extra
};

export type IncidentState = "open" | "acknowledged" | "resolved";

export type IncidentRecord = {
  id: string;
  number: number;
  title: string;
  status: IncidentState;
  severity: AlertSeverity;
  monitor_id: string | null;
  server_id: string | null;
  acknowledged_by: string | null;
  acknowledged_at: string | null;
  resolved_by: string | null;
  resolved_at: string | null;
  created_at: string;
  updated_at: string;
  target_name: string; // demo extra
};

export type IncidentTimelineEvent = {
  id: number;
  type: "opened" | "alert_added" | "acknowledged" | "comment" | "resolved" | "notified";
  actor_user_id: string | null;
  actor_name: string | null; // demo extra
  alert_id: string | null;
  body: string | null;
  created_at: string;
};

// ---- Team and settings (members match the backend's MemberOut) ----
export type Role = "owner" | "admin" | "member" | "viewer";

export type Member = {
  user_id: string;
  email: string;
  full_name: string;
  role: Role;
  joined_at: string;
  status: "active" | "invited"; // demo extra until invitations exist
  last_active_at: string | null; // demo extra
};

export type ApiKey = { id: string; name: string; prefix: string; created_at: string; last_used_at: string | null };

export type Settings = {
  profile: { full_name: string; email: string; timezone: string };
  organization: { id: string; name: string; slug: string; plan: string };
  notifications: { email: boolean; slack_webhook_set: boolean; daily_summary: boolean; notify_on: "critical" | "warning" | "all" };
  api_keys: ApiKey[];
  my_role: Role;
};

// ---- Predictive insights (GET /orgs/{org_id}/insights/predictive) ----

export type AnomalyMethod = "zscore" | "isolation_forest";

export type MetricSpike = {
  server_id: string;
  server_name: string;
  metric: "cpu_percent" | "memory_percent";
  start: string;
  end: string;
  peak: number;
  baseline: number;
  score: number;
};

export type DiskForecastStatus = "full" | "critical" | "warning" | "ok" | "stable" | "insufficient_data";

export type DiskForecast = {
  server_id: string;
  server_name: string;
  status: DiskForecastStatus;
  current_percent: number | null;
  growth_per_day: number | null;
  hits_threshold_at: string | null;
  hours_left: number | null;
  confidence: number | null;
  samples: number;
};

export type PredictiveInsights = {
  generated_at: string;
  method: AnomalyMethod;
  anomaly_window_hours: number;
  forecast_window_days: number;
  threshold_percent: number;
  servers_analyzed: number;
  spikes: MetricSpike[];
  disk_forecasts: DiskForecast[];
};

// ---- Alert noise reduction (GET /orgs/{org_id}/reports/noise) ----

export type NoisyService = {
  name: string;
  kind: "server" | "application";
  alerts: number;
  share_percent: number;
  flapping_alerts: number; // recovered within 5 minutes
  incidents: number;
};

export type NoiseReport = {
  from: string;
  to: string;
  raw_alerts: number;
  alerts_in_incidents: number;
  incidents: number;
  compression_ratio: number | null;
  noise_reduction_percent: number | null;
  alert_groups: number;
  group_compression_ratio: number | null;
  resolved_incidents: number;
  mean_time_to_resolve_seconds: number | null;
  top_noisy_services: NoisyService[];
};

// ---- Plans (GET /orgs/{org_id}/billing) ----

export type PlanId = "free" | "pro" | "business";

export type Plan = { id: PlanId; name: string; price_per_month: number; max_servers: number; description: string };

export type Billing = {
  plan: Plan;
  usage: { servers: number; max_servers: number };
  plans: Plan[];
  can_change_plan: boolean; // owners can switch from the dashboard (no payment provider yet)
  contact_email: string; // where to ask for an upgrade when can_change_plan is false
};
