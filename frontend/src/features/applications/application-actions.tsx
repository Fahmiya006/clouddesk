"use client";

import { useState } from "react";
import { Loader2, Pause, Play, RefreshCw } from "lucide-react";
import { Button } from "@/components/ui/button";
import { USE_API } from "@/lib/config";
import { latestCheck, setMonitorPaused } from "@/services/actions";
import type { Monitor, MonitorStatus } from "@/types/monitoring";
import { MonitorStatusBadge } from "./monitor-status";

// Status + Pause/Resume + Check now.
// Live mode: Pause/Resume call the API; "Latest check" shows the newest result
// (the backend checks on its own schedule and has no "check now" yet).
export function ApplicationActions({ monitor }: { monitor: Monitor }) {
  const [status, setStatus] = useState<MonitorStatus>(monitor.current_status);
  const [busy, setBusy] = useState<"check" | "pause" | null>(null);
  const [result, setResult] = useState<{ ok: boolean; text: string } | null>(null);

  async function checkNow() {
    setBusy("check");
    setResult(null);
    try {
      if (USE_API) {
        const r = await latestCheck(monitor.id);
        setResult(
          !r ? { ok: false, text: "No checks yet. The first one runs within a minute." }
            : r.is_up ? { ok: true, text: `OK: HTTP ${r.status_code} in ${r.response_time_ms} ms` }
            : { ok: false, text: `Failing: ${r.error ?? `HTTP ${r.status_code}`}` },
        );
      } else {
        await new Promise((r) => setTimeout(r, 900));
        setResult(status === "down"
          ? { ok: false, text: "Still failing: connection timed out after 10s" }
          : { ok: true, text: `OK: HTTP 200 in ${monitor.last_response_ms ?? 240} ms` });
      }
    } catch (e) {
      setResult({ ok: false, text: e instanceof Error ? e.message : "Something went wrong." });
    } finally {
      setBusy(null);
    }
  }

  async function togglePause() {
    const pause = status !== "paused";
    setBusy("pause");
    try {
      await setMonitorPaused(monitor.id, pause);
      setStatus(pause ? "paused" : "pending");
    } catch (e) {
      setResult({ ok: false, text: e instanceof Error ? e.message : "Could not change the monitor." });
    } finally {
      setBusy(null);
    }
  }

  const paused = status === "paused";
  return (
    <div className="flex flex-col items-start gap-2 sm:items-end">
      <div className="flex flex-wrap items-center gap-2">
        <MonitorStatusBadge status={status} />
        <Button variant="outline" size="sm" onClick={checkNow} disabled={busy !== null || paused}>
          {busy === "check" ? <Loader2 className="animate-spin" /> : <RefreshCw />} {USE_API ? "Latest check" : "Check now"}
        </Button>
        <Button variant="outline" size="sm" onClick={togglePause} disabled={busy !== null}>
          {busy === "pause" ? <Loader2 className="animate-spin" /> : paused ? <Play /> : <Pause />} {paused ? "Resume" : "Pause"}
        </Button>
      </div>
      {result && <p className={`text-xs ${result.ok ? "text-ok" : "text-bad"}`} role="status">{result.text}</p>}
    </div>
  );
}
