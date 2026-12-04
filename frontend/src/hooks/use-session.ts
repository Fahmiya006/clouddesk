"use client";

import { useEffect, useState } from "react";
import { getMeClient, getOrgIdClient, orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";

type Session = { name: string; email: string; orgName: string; role: string; openIncidents: number | null };

// Shared between the sidebar and top bar so they don't fetch twice.
let shared: { at: number; promise: Promise<Session | null> } | null = null;

async function fetchSession(): Promise<Session | null> {
  try {
    const me = await getMeClient();
    const orgId = await getOrgIdClient();
    const org = me.organizations.find((o) => o.id === orgId);
    const overview = await orgFetch<{ open_incidents: number }>("/overview").catch(() => null);
    return { name: me.full_name, email: me.email, orgName: org?.name ?? "", role: org?.role ?? "", openIncidents: overview?.open_incidents ?? null };
  } catch {
    return null; // the page itself handles sign-in problems
  }
}

const demo: Session = { name: "Dana Kim", email: "dana.kim@acme.example", orgName: "Acme Cloud", role: "owner", openIncidents: 3 };

// Who is signed in, their organization, and the open-incident count for the top bar.
// Refreshes the count every 60 seconds.
export function useSession() {
  const [session, setSession] = useState<Session | null>(USE_API ? null : demo);

  useEffect(() => {
    if (!USE_API) return;
    let alive = true;
    async function load() {
      if (!shared || Date.now() - shared.at > 30_000) shared = { at: Date.now(), promise: fetchSession() };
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
