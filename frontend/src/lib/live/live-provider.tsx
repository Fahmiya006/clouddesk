"use client";

import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { API_PREFIX, USE_API } from "@/lib/config";
import { getOrgIdClient } from "@/lib/api/client";
import type { LiveEvent, LiveStatus } from "./events";

type Listener = (event: LiveEvent) => void;
type LiveContext = { status: LiveStatus; transport: string | null; lastEventAt: number | null; subscribe: (fn: Listener) => () => void };

const Ctx = createContext<LiveContext>({ status: "offline", transport: null, lastEventAt: null, subscribe: () => () => {} });

// How often server-rendered parts (status badges, summary cards, alert lists) are
// re-fetched in response to live events. Charts update instantly from the event itself.
const REFRESH_AFTER_CHANGE_MS = 1_500; // an alert fired, a server went offline...
const REFRESH_AFTER_METRICS_MS = 20_000; // routine metrics: at most every 20 s

// One live connection per open tab, shared by every component on the page.
// API mode: Server-Sent Events from /api/v1/orgs/{current org}/live (login cookie,
// org membership checked by the API). Demo mode: simulated metrics, so visitors see it move.
export function LiveProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const listeners = useRef(new Set<Listener>());
  const [status, setStatus] = useState<LiveStatus>(USE_API ? "connecting" : "demo");
  const [transport, setTransport] = useState<string | null>(USE_API ? null : "demo");
  const [lastEventAt, setLastEventAt] = useState<number | null>(null);

  useEffect(() => {
    const emit = (e: LiveEvent) => {
      setLastEventAt(Date.now());
      listeners.current.forEach((fn) => fn(e));
    };
    if (!USE_API) return startDemo(emit);

    let source: EventSource | null = null;
    let closed = false;
    let retry: ReturnType<typeof setTimeout> | undefined;
    let failures = 0;

    // Soft-refresh server components (no page reload, client state kept).
    let refreshTimer: ReturnType<typeof setTimeout> | undefined;
    let lastRefresh = Date.now();
    const scheduleRefresh = (delay: number) => {
      if (refreshTimer) return;
      refreshTimer = setTimeout(() => {
        refreshTimer = undefined;
        lastRefresh = Date.now();
        router.refresh();
      }, delay);
    };

    async function connect() {
      const orgId = await getOrgIdClient().catch(() => undefined);
      if (closed || !orgId) return setStatus("offline");
      source = new EventSource(`${API_PREFIX}/orgs/${orgId}/live`, { withCredentials: true });
      source.onopen = () => {
        failures = 0;
        setStatus("live");
      };
      source.onmessage = (msg) => {
        let event: LiveEvent;
        try {
          event = JSON.parse(msg.data);
        } catch {
          return;
        }
        if (event.org_id !== orgId) return; // never show another org's data
        if (event.type === "hello") setTransport(event.transport);
        if (event.type === "revoked") {
          source?.close();
          return setStatus("offline");
        }
        if (event.type === "alert" || event.type === "server_status" || event.type === "monitor") {
          scheduleRefresh(REFRESH_AFTER_CHANGE_MS);
        } else if (event.type === "metrics" && Date.now() - lastRefresh > REFRESH_AFTER_METRICS_MS) {
          scheduleRefresh(0);
        }
        emit(event);
      };
      source.onerror = () => {
        if (source?.readyState === EventSource.CONNECTING) return setStatus("reconnecting"); // browser retries
        // Closed for good (e.g. 401 after the access token expired): renew the
        // login cookie, then reconnect with back-off.
        source?.close();
        setStatus("reconnecting");
        failures += 1;
        retry = setTimeout(async () => {
          await fetch(`${API_PREFIX}/auth/refresh`, { method: "POST", credentials: "include" }).catch(() => null);
          if (!closed) connect();
        }, Math.min(30_000, 1_000 * 2 ** failures));
      };
    }

    connect();
    return () => {
      closed = true;
      source?.close();
      clearTimeout(retry);
      clearTimeout(refreshTimer);
    };
  }, [router]);

  const subscribe = useCallback((fn: Listener) => {
    listeners.current.add(fn);
    return () => {
      listeners.current.delete(fn);
    };
  }, []);

  const value = useMemo(() => ({ status, transport, lastEventAt, subscribe }), [status, transport, lastEventAt, subscribe]);
  return <Ctx.Provider value={value}>{children}</Ctx.Provider>;
}

export function useLive() {
  return useContext(Ctx);
}

// Calls `fn` for every live event (latest `fn` is always used).
export function useLiveEvents(fn: Listener) {
  const { subscribe } = useLive();
  const ref = useRef(fn);
  useEffect(() => {
    ref.current = fn;
  });
  useEffect(() => subscribe((e) => ref.current(e)), [subscribe]);
}

// ---------- Demo mode: a few simulated servers reporting every 3 seconds ----------

function startDemo(emit: Listener) {
  const servers = ["web-1", "web-2", "db-1"].map((name, i) => ({ id: `demo-${name}`, name, cpu: 30 + i * 15, mem: 45 + i * 10 }));
  const walk = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v + (Math.random() - 0.5) * 8));
  emit({ type: "hello", org_id: "demo", at: new Date().toISOString(), transport: "demo" });
  const t = setInterval(() => {
    for (const s of servers) {
      s.cpu = walk(s.cpu, 5, 95);
      s.mem = walk(s.mem, 20, 90);
      emit({
        type: "metrics", org_id: "demo", at: new Date().toISOString(), server_id: s.id, server_name: s.name, status: "online",
        point: {
          recorded_at: new Date().toISOString(), cpu_percent: s.cpu, memory_percent: s.mem, disk_percent: 50,
          net_in_bytes_per_sec: 400_000 + Math.random() * 300_000, net_out_bytes_per_sec: 250_000 + Math.random() * 200_000,
        },
      });
    }
  }, 3_000);
  return () => clearInterval(t);
}
