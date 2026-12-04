import type { Health, Server } from "@/types/monitoring";

// Thresholds that decide a server's health colour.
// Keep these in one place so the list, detail page and dashboard agree.
export const WARN_AT = 75;
export const CRITICAL_AT = 90;

export function serverHealth(s: Server): Health | "offline" {
  if (s.status === "offline") return "offline";
  if (!s.latest) return "healthy";
  const worst = Math.max(s.latest.cpu_percent, s.latest.memory_percent, s.latest.disk_percent);
  if (worst >= CRITICAL_AT) return "critical";
  if (worst >= WARN_AT) return "warning";
  return "healthy";
}
