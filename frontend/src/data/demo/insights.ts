import type { PredictiveInsights } from "@/types/monitoring";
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
