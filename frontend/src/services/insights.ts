"use client";

import { demoDiagnosis, demoPredictiveInsights } from "@/data/demo/insights";
import { orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import type { AnomalyMethod, IncidentDiagnosis, IncidentRecord, PredictiveInsights } from "@/types/monitoring";

// Data science + AI features, called from the browser.
//   GET  /orgs/{org_id}/insights/predictive?method=zscore|isolation_forest
//   POST /orgs/{org_id}/incidents/{id}/diagnose

const delay = (ms: number) => new Promise((r) => setTimeout(r, ms));

export async function getPredictiveInsights(method: AnomalyMethod = "zscore"): Promise<PredictiveInsights> {
  if (USE_API) return orgFetch<PredictiveInsights>(`/insights/predictive?method=${method}`);
  await delay(500);
  return demoPredictiveInsights(method);
}

export async function diagnoseIncident(incident: IncidentRecord): Promise<IncidentDiagnosis> {
  if (USE_API) return orgFetch<IncidentDiagnosis>(`/incidents/${incident.id}/diagnose`, { method: "POST" });
  await delay(1200);
  return demoDiagnosis(incident);
}
