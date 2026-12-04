"use client";

import { demoNoiseReport, demoPredictiveInsights } from "@/data/demo/insights";
import { orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import type { AnomalyMethod, NoiseReport, PredictiveInsights } from "@/types/monitoring";

// Data science features, called from the browser.
//   GET  /orgs/{org_id}/insights/predictive?method=zscore|isolation_forest
//   GET  /orgs/{org_id}/reports/noise?from=&to=

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getPredictiveInsights(method: AnomalyMethod = "zscore"): Promise<PredictiveInsights> {
  if (USE_API) return orgFetch<PredictiveInsights>(`/insights/predictive?method=${method}`);
  await delay(500);
  return demoPredictiveInsights(method);
}

// `from` and `to` are ISO timestamps (the backend allows at most 90 days).
export async function getNoiseReport(from: string, to: string): Promise<NoiseReport> {
  if (USE_API) return orgFetch<NoiseReport>(`/reports/noise?from=${encodeURIComponent(from)}&to=${encodeURIComponent(to)}`);
  await delay(400);
  return demoNoiseReport(from, to);
}
