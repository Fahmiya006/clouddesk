import type { NoiseReport, PredictiveInsights } from "@/types/monitoring";
import { demoServers } from "./servers";

// Demo answers shaped exactly like the backend's, so the cards look the same offline.

const HOUR = 3_600_000;
const at = (hoursFromNow: number) => new Date(Date.now() + hoursFromNow * HOUR).toISOString();

export function demoPredictiveInsights(method: PredictiveInsights["method"]): PredictiveInsights {
  const [a, b, c, d] = demoServers;
  const s = (srv: typeof a | undefined) => ({ server_id: srv?.id ?? "srv-x", server_name: srv?.name ?? "server" });
  const spikes: PredictiveInsights["spikes"] = [
    { ...s(a), metric: "cpu_percent", start: at(-2.2), end: at(-2), peak: 96.4, baseline: 31.2, score: 5.8 },
    { ...s(b), metric: "memory_percent", start: at(-9), end: at(-8.5), peak: 93.1, baseline: 58.4, score: 4.1 },
  ];
  if (method === "isolation_forest") {
    spikes.push({ ...s(c), metric: "cpu_percent", start: at(-15), end: at(-15), peak: 71.5, baseline: 22.8, score: 2.7 });
  }
  return {
    generated_at: new Date().toISOString(),
    method,
    anomaly_window_hours: 24,
    forecast_window_days: 7,
    threshold_percent: 95,
    servers_analyzed: demoServers.length,
    spikes,
    disk_forecasts: [
      { ...s(b), status: "critical", current_percent: 91.6, growth_per_day: 4.8, hits_threshold_at: at(17), hours_left: 17, confidence: 0.94, samples: 168 },
      { ...s(a), status: "warning", current_percent: 78.2, growth_per_day: 3.1, hits_threshold_at: at(130), hours_left: 130, confidence: 0.81, samples: 168 },
      { ...s(c), status: "ok", current_percent: 52.0, growth_per_day: 0.6, hits_threshold_at: at(1720), hours_left: 1720, confidence: 0.42, samples: 168 },
      { ...s(d), status: "stable", current_percent: 34.5, growth_per_day: 0, hits_threshold_at: null, hours_left: null, confidence: 0.12, samples: 168 },
    ],
  };
}

export function demoNoiseReport(from: string, to: string): NoiseReport {
  const days = Math.max(1, Math.round((new Date(to).getTime() - new Date(from).getTime()) / 86_400_000));
  const scale = (n: number) => Math.max(1, Math.round((n * days) / 30));
  const names = demoServers.map((s) => s.name);
  const top: NoiseReport["top_noisy_services"] = [
    { name: names[1] ?? "db-1", kind: "server", alerts: scale(84), share_percent: 0, flapping_alerts: scale(31), incidents: scale(6) },
    { name: names[0] ?? "web-1", kind: "server", alerts: scale(57), share_percent: 0, flapping_alerts: scale(12), incidents: scale(4) },
    { name: "Checkout API", kind: "application", alerts: scale(41), share_percent: 0, flapping_alerts: scale(18), incidents: scale(3) },
    { name: names[2] ?? "api-1", kind: "server", alerts: scale(22), share_percent: 0, flapping_alerts: scale(2), incidents: scale(2) },
    { name: names[3] ?? "worker-1", kind: "server", alerts: scale(13), share_percent: 0, flapping_alerts: scale(5), incidents: scale(1) },
  ];
  const raw = scale(248);
  top.forEach((s) => (s.share_percent = Math.round((s.alerts * 1000) / raw) / 10));
  const linked = scale(132);
  const incidents = scale(16);
  return {
    from,
    to,
    raw_alerts: raw,
    alerts_in_incidents: linked,
    incidents,
    compression_ratio: Math.round((linked / incidents) * 100) / 100,
    noise_reduction_percent: Math.round((1 - incidents / linked) * 1000) / 10,
    alert_groups: scale(38),
    group_compression_ratio: Math.round((raw / scale(38)) * 100) / 100,
    resolved_incidents: incidents - 1,
    mean_time_to_resolve_seconds: 47 * 60,
    top_noisy_services: top,
  };
}
