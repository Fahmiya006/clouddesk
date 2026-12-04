import type { MetricPoint, TimeRange } from "@/types/monitoring";

// Builds realistic-looking metric curves with a fixed formula,
// so the numbers are the same on every page load (no random jumps).
function wave(i: number, n: number, base: number, amp: number, spike = 0) {
  const v = base + amp * Math.sin((i / n) * Math.PI * 2 - 1.2) + ((i * 7) % 5) - 2 + spike;
  return Math.round(Math.max(0, Math.min(100, v)) * 10) / 10;
}

type Bases = { cpu: number; memory: number; disk: number; net: number };
const fleet: Bases = { cpu: 44, memory: 61, disk: 48, net: 1 };

function build(n: number, label: (i: number) => string, spikeAt: number, b: Bases = fleet): MetricPoint[] {
  return Array.from({ length: n }, (_, i) => {
    const spike = i === spikeAt ? 1 : 0;
    return {
      time: label(i),
      cpuAvg: wave(i, n, b.cpu, Math.min(14, b.cpu / 2), spike * 12),
      cpuPeak: wave(i, n, b.cpu + 22, Math.min(16, b.cpu / 2), spike * 22),
      memory: wave(i, n, b.memory, 6),
      disk: Math.round((b.disk - 3 + (i / n) * 3) * 10) / 10, // disk slowly fills up
      netIn: Math.round(wave(i, n, 52, 28) * 9.6 * b.net),
      netOut: Math.round(wave(i, n, 34, 18) * 7.2 * b.net),
    };
  });
}

const days = ["Thu", "Fri", "Sat", "Sun", "Mon", "Tue", "Wed"];

function allRanges(b?: Bases): Record<TimeRange, MetricPoint[]> {
  return {
    "1h": build(12, (i) => `${String(i * 5).padStart(2, "0")}m`, 9, b),
    "24h": build(24, (i) => `${String(i).padStart(2, "0")}:00`, 19, b),
    "7d": build(28, (i) => `${days[Math.floor(i / 4)]} ${String((i % 4) * 6).padStart(2, "0")}h`, 25, b),
  };
}

export const demoMetrics = allRanges();

// Per-server curves, centred on that server's current values.
export function demoServerMetrics(cpu: number, memory: number, disk: number) {
  return allRanges({ cpu: Math.max(5, cpu - 8), memory, disk, net: 0.25 });
}
