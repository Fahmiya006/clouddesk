"use client";

import { useEffect, useState } from "react";
import { getMeClient, getOrgIdClient, orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";

export type OrgSummary = { id: string; name: string; role: string };
type Session = {
  name: string; email: string; orgId: string; orgName: string; role: string;
  orgs: OrgSummary[]; openIncidents: number | null;
};

// Shared between the sidebar and top bar so they don't fetch twice.
let shared: { at: number; promise: Promise<Session | null> } | null = null;

async function fetchSession(): Promise<Session | null> {
  try {
    const me = await getMeClient();
    const orgId = await getOrgIdClient();
    const org = me.organizations.find((o) => o.id === orgId);
    const overview = await orgFetch<{ open_incidents: number }>("/overview").catch(() => null);
    return {
      name: me.full_name, email: me.email, orgId: org?.id ?? "", orgName: org?.name ?? "", role: org?.role ?? "",
      orgs: me.organizations.map((o) => ({ id: o.id, name: o.name, role: o.role })),
      openIncidents: overview?.open_incidents ?? null,
    };
  } catch {
    return null; // the page itself handles sign-in problems
  }
}

const demoOrgs: OrgSummary[] = [
  { id: "demo-acme", name: "Acme Cloud", role: "owner" },
  { id: "demo-acme-staging", name: "Acme Staging", role: "admin" },
  { id: "demo-globex", name: "Globex Labs", role: "viewer" },
];
function demoSession(): Session {
  const chosen = typeof document === "undefined" ? undefined : document.cookie.match(/(?:^|; )cd_org=([^;]+)/)?.[1];
  const org = demoOrgs.find((o) => o.id === chosen) ?? demoOrgs[0];
  return { name: "Dana Kim", email: "dana.kim@acme.example", orgId: org.id, orgName: org.name, role: org.role, orgs: demoOrgs, openIncidents: 3 };
}

// Forget the cached session (after switching or creating an organization).
export function resetSession() {
  shared = null;
}

// Who is signed in, their organization, and the open-incident count for the top bar.
// Refreshes the count every 60 seconds.
export function useSession() {
  const [session, setSession] = useState<Session | null>(null);

  useEffect(() => {
    let alive = true;
    async function load() {
      if (!shared || Date.now() - shared.at > 30_000) shared = { at: Date.now(), promise: USE_API ? fetchSession() : Promise.resolve(demoSession()) };
      const s = await shared.promise;
      if (alive && s) setSession(s);
    }
    load();
    const t = setInterval(load, 60_000);
    return () => {
      alive = false;
      clearInterval(t);
    };
  }, []);

  return session;
}
