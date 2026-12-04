"use client";

import { demoPredictiveInsights } from "@/data/demo/insights";
import { orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import type { AnomalyMethod, PredictiveInsights } from "@/types/monitoring";

// Data science features, called from the browser.
//   GET  /orgs/{org_id}/insights/predictive?method=zscore|isolation_forest

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getPredictiveInsights(method: AnomalyMethod = "zscore"): Promise<PredictiveInsights> {
  if (USE_API) return orgFetch<PredictiveInsights>(`/insights/predictive?method=${method}`);
  await delay(500);
  return demoPredictiveInsights(method);
}
