"use client";

import { API_PREFIX } from "@/lib/config";
import { ApiError, toApiError } from "./errors";

// Calls the API from the browser (forms and buttons).
// Cookies are sent automatically; tokens are never stored in JavaScript.

let refreshing: Promise<boolean> | null = null;

async function refresh() {
  // Several requests may fail at once: share one refresh call.
  refreshing ??= fetch(`${API_PREFIX}/auth/refresh`, { method: "POST", credentials: "include" })
    .then((r) => r.ok)
    .catch(() => false)
    .finally(() => setTimeout(() => (refreshing = null), 0));
  return refreshing;
}

export async function apiFetch<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}, retry = true): Promise<T> {
  const { json, ...rest } = init;
  const res = await fetch(`${API_PREFIX}${path}`, {
    ...rest,
    credentials: "include",
    headers: { accept: "application/json", ...(json !== undefined ? { "content-type": "application/json" } : {}), ...rest.headers },
    body: json !== undefined ? JSON.stringify(json) : rest.body,
  }).catch(() => {
    throw new ApiError(0, "Can't reach the server. Check your connection.");
  });

  if (res.status === 401 && retry && !path.startsWith("/auth/")) {
    if (await refresh()) return apiFetch<T>(path, init, false);
    window.location.href = `/login?next=${encodeURIComponent(window.location.pathname)}`;
    throw new ApiError(401, "Please sign in again.");
  }
  if (!res.ok) throw await toApiError(res);
  if (res.status === 204) return undefined as T;
  const type = res.headers.get("content-type") ?? "";
  return (type.includes("json") ? await res.json() : undefined) as T;
}

type MeLite = { id: string; email: string; full_name: string; organizations: { id: string; name: string; role: string }[] };
let mePromise: Promise<MeLite> | null = null;

// The signed-in user and their organizations, fetched once per page load.
export function getMeClient() {
  mePromise ??= apiFetch<MeLite>("/me").catch((e) => {
    mePromise = null;
    throw e;
  });
  return mePromise;
}

export async function getOrgIdClient() {
  const me = await getMeClient();
  const chosen = document.cookie.match(/(?:^|; )cd_org=([^;]+)/)?.[1];
  return (me.organizations.find((o) => o.id === chosen) ?? me.organizations[0])?.id;
}

// fetch /orgs/{current org}/...
export async function orgFetch<T = unknown>(path: string, init: RequestInit & { json?: unknown } = {}) {
  const orgId = await getOrgIdClient();
  if (!orgId) throw new ApiError(400, "Your account isn't part of any organization yet.");
  return apiFetch<T>(`/orgs/${orgId}${path}`, init);
}

export function resetSessionCache() {
  mePromise = null;
}
