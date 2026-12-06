"use client";

import { orgFetch, apiFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import type {
  AlertRule, Billing, CheckResult, IncidentRecord, Member, Monitor, MonitorCreate, PlanId, Role,
} from "@/types/monitoring";

// Everything the user can CHANGE from the browser (buttons and forms).
// With NEXT_PUBLIC_USE_API=true these call the backend; otherwise they
// return demo results so the page still behaves the same.
// Errors are thrown as ApiError (see lib/api/errors.ts); forms show err.message
// and err.fields next to the inputs.

const nowIso = () => new Date().toISOString();

// ---- Servers ----

// Registers a server and returns its agent key. The key is shown only once.
export async function createServer(name: string): Promise<{ id: string; name: string; agentKey: string }> {
  if (USE_API) {
    const r = await orgFetch<{ server: { id: string; name: string }; agent_key: string }>("/servers", {
      method: "POST",
      json: { name, tags: [] },
    });
    return { id: r.server.id, name: r.server.name, agentKey: r.agent_key };
  }
  return { id: `srv-${Math.random().toString(36).slice(2, 8)}`, name, agentKey: "cd_agent_demo_key_not_real" };
}

// ---- Plan ----

// Owner only. Switches plan straight away while no payment provider is connected.
export async function changePlan(plan: PlanId): Promise<Billing | null> {
  if (USE_API) return orgFetch<Billing>("/billing/plan", { method: "PUT", json: { plan } });
  await new Promise((r) => setTimeout(r, 600));
  return null;
}

// ---- Applications (monitors) ----

export async function createMonitor(input: MonitorCreate): Promise<Monitor> {
  const extras = { uptime: { "24h": null, "7d": null, "30d": null }, last_response_ms: null, last_status_code: null };
  if (USE_API) {
    // The backend checks the URL again (SSRF protection) and returns 422 if it's not allowed.
    const m = await orgFetch<Omit<Monitor, keyof typeof extras>>("/monitors", { method: "POST", json: input });
    return { ...m, ...extras };
  }
  return {
    ...input,
    ...extras,
    id: `mon-${Math.random().toString(36).slice(2, 8)}`,
    type: "http",
    request_headers: null,
    is_active: true,
    current_status: "pending",
    last_checked_at: null,
    next_check_at: new Date(Date.now() + 30_000).toISOString(),
    created_at: nowIso(),
    updated_at: nowIso(),
  };
}

export async function setMonitorPaused(id: string, paused: boolean) {
  if (USE_API) await orgFetch(`/monitors/${id}/${paused ? "pause" : "resume"}`, { method: "POST" });
}

// The backend has no "check now" endpoint yet, so live mode shows the most recent result.
export async function latestCheck(id: string): Promise<CheckResult | null> {
  if (!USE_API) return null;
  const page = await orgFetch<{ items: CheckResult[] }>(`/monitors/${id}/results?limit=1`);
  return page.items[0] ?? null;
}

// ---- Alert rules ----

export type RuleInput = Pick<AlertRule,
  "name" | "target_type" | "server_id" | "monitor_id" | "metric" | "operator" | "threshold" | "aggregation" | "window_seconds" | "for_seconds" | "severity">;

export async function createRule(input: RuleInput, targetName: string): Promise<AlertRule> {
  if (USE_API) {
    const r = await orgFetch<Omit<AlertRule, "target_name">>("/alert-rules", { method: "POST", json: input });
    return { ...r, target_name: targetName };
  }
  return {
    ...input,
    id: `rul-${Math.random().toString(36).slice(2, 7)}`,
    is_enabled: true,
    muted_until: null,
    state: "ok",
    state_changed_at: nowIso(),
    last_evaluated_at: null,
    last_value: null,
    created_at: nowIso(),
    updated_at: nowIso(),
    target_name: targetName,
  };
}

export async function muteRule(id: string, until: string | null): Promise<{ muted_until: string | null }> {
  if (USE_API) {
    const r = until
      ? await orgFetch<AlertRule>(`/alert-rules/${id}/mute`, { method: "POST", json: { until } })
      : await orgFetch<AlertRule>(`/alert-rules/${id}/unmute`, { method: "POST" });
    return { muted_until: r.muted_until };
  }
  return { muted_until: until };
}

export async function setRuleEnabled(id: string, is_enabled: boolean) {
  if (USE_API) await orgFetch(`/alert-rules/${id}`, { method: "PATCH", json: { is_enabled } });
}

// ---- Incidents ----

type IncidentOut = Omit<IncidentRecord, "target_name">;

export async function acknowledgeIncident(id: string): Promise<Partial<IncidentRecord>> {
  if (USE_API) return orgFetch<IncidentOut>(`/incidents/${id}/acknowledge`, { method: "POST" });
  return { status: "acknowledged", acknowledged_at: nowIso() };
}

export async function resolveIncident(id: string, note: string): Promise<Partial<IncidentRecord>> {
  if (USE_API) return orgFetch<IncidentOut>(`/incidents/${id}/resolve`, { method: "POST", json: { note: note || null } });
  return { status: "resolved", resolved_at: nowIso() };
}

// ---- Team ----

// The backend adds people who already have a CloudDesk account (no email invites yet).
export async function addMember(email: string, role: Role): Promise<Member> {
  if (USE_API) {
    const m = await orgFetch<Omit<Member, "status" | "last_active_at">>("/members", { method: "POST", json: { email, role } });
    return { ...m, status: "active", last_active_at: null };
  }
  return {
    user_id: `usr-${Math.random().toString(36).slice(2, 8)}`,
    email,
    full_name: email.split("@")[0],
    role,
    joined_at: nowIso(),
    status: "invited",
    last_active_at: null,
  };
}

export async function changeRole(userId: string, role: Role) {
  if (USE_API) await orgFetch(`/members/${userId}`, { method: "PATCH", json: { role } });
}

export async function removeMember(userId: string) {
  if (USE_API) await orgFetch(`/members/${userId}`, { method: "DELETE" });
}

// ---- Settings ----

export async function updateProfile(full_name: string) {
  if (USE_API) await apiFetch("/me", { method: "PATCH", json: { full_name } });
  else await new Promise((r) => setTimeout(r, 600));
}

export async function updateOrgName(name: string) {
  if (USE_API) await orgFetch("", { method: "PATCH", json: { name } });
  else await new Promise((r) => setTimeout(r, 600));
}
