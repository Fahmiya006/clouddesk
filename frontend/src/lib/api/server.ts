import "server-only";
import { cache } from "react";
import { cookies, headers } from "next/headers";
import { redirect } from "next/navigation";
import { API_PREFIX, API_URL } from "@/lib/config";
import { toApiError } from "./errors";

// Calls the API from the Next.js server (inside server components / services).
// It forwards the user's login cookies, so the API knows who is asking.

async function call<T>(path: string, { allow404 = false } = {}): Promise<T | null> {
  const cookieHeader = (await cookies()).toString();
  let res: Response;
  try {
    res = await fetch(`${API_URL}${API_PREFIX}${path}`, {
      headers: { cookie: cookieHeader, accept: "application/json" },
      cache: "no-store",
    });
  } catch {
    throw new Error("Can't reach the CloudDesk API. Is the backend running?");
  }
  if (res.status === 401) {
    // Access token expired: let the browser swap its refresh cookie for a new one.
    const here = (await headers()).get("x-pathname") ?? "/dashboard";
    redirect(`/refresh?next=${encodeURIComponent(here)}`);
  }
  if (res.status === 404 && allow404) return null;
  if (!res.ok) throw await toApiError(res);
  return (await res.json()) as T;
}

export const apiGet = <T>(path: string) => call<T>(path) as Promise<T>;
export const apiGetOrNull = <T>(path: string) => call<T>(path, { allow404: true });

export type Me = {
  id: string;
  email: string;
  full_name: string;
  email_verified: boolean;
  organizations: { id: string; name: string; slug: string; role: "owner" | "admin" | "member" | "viewer" }[];
};

// cache(): called many times while rendering one page, but fetched once.
export const getMe = cache(() => apiGet<Me>("/me"));

export const getCurrentOrg = cache(async () => {
  const me = await getMe();
  const chosen = (await cookies()).get("cd_org")?.value;
  const org = me.organizations.find((o) => o.id === chosen) ?? me.organizations[0];
  if (!org) throw new Error("Your account isn't part of any organization yet.");
  return org;
});

// GET /orgs/{current org}/...
export async function orgGet<T>(path: string) {
  const org = await getCurrentOrg();
  return apiGet<T>(`/orgs/${org.id}${path}`);
}
export async function orgGetOrNull<T>(path: string) {
  const org = await getCurrentOrg();
  return apiGetOrNull<T>(`/orgs/${org.id}${path}`);
}

// Builds "?a=1&b=2", skipping empty values. Arrays repeat the key.
export function qs(params: Record<string, string | number | undefined | null | string[]>) {
  const sp = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v === undefined || v === null || v === "") continue;
    if (Array.isArray(v)) v.forEach((x) => sp.append(k, x));
    else sp.set(k, String(v));
  }
  const s = sp.toString();
  return s ? `?${s}` : "";
}
