import type { IncidentDiagnosis, IncidentRecord, PredictiveInsights } from "@/types/monitoring";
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

export function demoDiagnosis(incident: IncidentRecord): IncidentDiagnosis {
  const title = incident.title.toLowerCase();
  const base = { source: "rules" as const, model: null, generated_at: new Date().toISOString(), note: null };
  if (title.includes("disk")) {
    return {
      ...base,
      root_cause: "The disk is (almost) full, so programs can't write files, logs or database data.",
      suggested_fix: ["Find what is using space: sudo du -xh / | sort -h | tail -20", "Delete or compress old logs: sudo journalctl --vacuum-time=7d", "Set up log rotation, or grow the disk if usage is legitimate."],
      confidence: "high",
      evidence: ["Disk usage peaked at 96.2%.", 'Log: "write failed: No space left on device"'],
    };
  }
  if (title.includes("memory")) {
    return {
      ...base,
      root_cause: "The server ran out of memory. A process is using far more RAM than usual (often a memory leak or a traffic spike).",
      suggested_fix: ["See which processes use the most memory: ps aux --sort=-%mem | head", "Check for out-of-memory kills: dmesg -T | grep -i oom", "Restart the leaking service to recover now, then look for the leak."],
      confidence: "medium",
      evidence: ["Memory usage peaked at 94.0%."],
    };
  }
  if (incident.monitor_id) {
    return {
      ...base,
      root_cause: "The web server or load balancer is up, but the application behind it is not answering (crashed, restarting, or overloaded).",
      suggested_fix: ["Check that the application process/container is running.", "Look at the application's own logs for a crash or startup error.", "Restart it, and check recent deployments or config changes."],
      confidence: "high",
      evidence: ["4 of the last 5 checks failed.", "The application answered with HTTP 503."],
    };
  }
  return {
    ...base,
    root_cause: "The CPU is overloaded: a process is stuck in a busy loop, or there is more work than the server can handle.",
    suggested_fix: ["Find the busiest processes: top -o %CPU (or htop).", "Check for runaway jobs, cron tasks or a recent deployment.", "Restart the stuck process, or scale out / move to a bigger instance."],
    confidence: "medium",
    evidence: ["CPU usage peaked at 97.3%.", "1-minute load reached 11.4."],
  };
}
