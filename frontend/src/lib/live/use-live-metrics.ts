"use client";

import { useRef, useState } from "react";
import type { MetricPoint, TimeRange } from "@/types/monitoring";
import { useLiveEvents } from "./live-provider";
import type { LivePoint } from "./events";

const MAX_LIVE_POINTS = 60;
const STALE_MS = 5 * 60_000; // a server silent for 5 minutes no longer counts in the fleet average

const round = (v: number, d = 1) => Math.round(v * 10 ** d) / 10 ** d;
const mbps = (b: number | null | undefined) => round(((b ?? 0) * 8) / 1_000_000, 2);
// Same "HH:MM" UTC labels the server uses for the 1h/24h charts.
const label = (t: Date) => t.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit", timeZone: "UTC" });

// Adds incoming live metrics to the server-rendered chart data, so Recharts graphs
// move as soon as an agent reports. With `serverId`, follows one server; otherwise
// the whole fleet (CPU/memory averaged, network summed, like the server-side charts).
// When the page's data is refreshed from the server, the live points are folded in
// there and the local list starts again.
export function useLiveMetrics(base: Record<TimeRange, MetricPoint[]>, serverId?: string) {
  const latest = useRef(new Map<string, { at: number; p: LivePoint }>()); // newest point per server
  const [live, setLive] = useState<MetricPoint[]>([]);
  const [seenBase, setSeenBase] = useState(base);

  if (seenBase !== base) {
    // New server data arrived (router.refresh): it already contains these minutes.
    setSeenBase(base);
    setLive([]);
  }

  useLiveEvents((e) => {
    if (e.type !== "metrics" || (serverId && e.server_id !== serverId)) return;
    const now = Date.now();
    const next = latest.current;
    next.set(e.server_id, { at: now, p: e.point });
    for (const [id, v] of next) if (now - v.at > STALE_MS) next.delete(id);

    const pts = [...next.values()].map((v) => v.p);
    const avg = (f: (p: LivePoint) => number | null) => {
      const xs = pts.map(f).filter((x): x is number => x !== null && x !== undefined);
      return xs.length ? xs.reduce((a, b) => a + b, 0) / xs.length : 0;
    };
    const sum = (f: (p: LivePoint) => number | null) => pts.reduce((a, p) => a + (f(p) ?? 0), 0);
    const point: MetricPoint = {
      time: label(new Date(e.point.recorded_at)),
      cpuAvg: round(avg((p) => p.cpu_percent)),
      cpuPeak: round(Math.max(...pts.map((p) => p.cpu_percent))),
      memory: round(avg((p) => p.memory_percent)),
      disk: round(avg((p) => p.disk_percent)),
      netIn: mbps(sum((p) => p.net_in_bytes_per_sec)),
      netOut: mbps(sum((p) => p.net_out_bytes_per_sec)),
    };
    setLive((prev) => {
      const rest = prev.length && prev[prev.length - 1].time === point.time ? prev.slice(0, -1) : prev;
      return [...rest, point].slice(-MAX_LIVE_POINTS);
    });
  });

  // Keep `base` points whose minute isn't covered by a live point, then append live ones.
  const merge = (points: MetricPoint[], slide: boolean) => {
    if (!live.length) return points;
    const liveTimes = new Set(live.map((p) => p.time));
    const kept = points.filter((p) => !liveTimes.has(p.time));
    return slide ? [...kept.slice(Math.min(kept.length, live.length)), ...live] : [...kept, ...live];
  };
  return {
    metrics: { "1h": merge(base["1h"], true), "24h": merge(base["24h"], false), "7d": base["7d"] } as Record<TimeRange, MetricPoint[]>,
    receiving: live.length > 0,
  };
}

