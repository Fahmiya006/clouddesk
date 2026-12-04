"use client";

import { useState } from "react";
import { Plus } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { ApiError } from "@/lib/api/errors";
import { createRule } from "@/services/actions";
import type { AlertRule, AlertSeverity, RuleMetric, RuleOperator } from "@/types/monitoring";
import { metricLabel } from "./badges";

export type Target = { id: string; name: string };
type Props = { servers: Target[]; monitors: Target[]; onCreate: (r: AlertRule) => void };

const serverMetrics: RuleMetric[] = ["cpu_percent", "memory_percent", "disk_percent", "server_offline"];
const monitorMetrics: RuleMetric[] = ["status_down", "response_time_ms"];
const needsThreshold = (m: RuleMetric) => m !== "server_offline" && m !== "status_down";

function Row({ label, htmlFor, children, error }: { label: string; htmlFor: string; children: React.ReactNode; error?: string }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={htmlFor} className="text-sm font-medium">{label}</label>
      {children}
      {error && <p className="text-bad text-xs">{error}</p>}
    </div>
  );
}

// Create an alert rule (POST /alert-rules in live mode).
export function NewRuleSheet({ servers, monitors, onCreate }: Props) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [targetType, setTargetType] = useState<"server" | "monitor">("server");
  const [targetId, setTargetId] = useState(servers[0]?.id ?? "");
  const [metric, setMetric] = useState<RuleMetric>("cpu_percent");
  const [operator, setOperator] = useState<RuleOperator>("gt");
  const [threshold, setThreshold] = useState("90");
  const [windowMin, setWindowMin] = useState("5");
  const [severity, setSeverity] = useState<AlertSeverity>("warning");
  const [errors, setErrors] = useState<{ name?: string; threshold?: string; form?: string }>({});
  const [saving, setSaving] = useState(false);

  const targets = targetType === "server" ? servers : monitors;
  const metrics = targetType === "server" ? serverMetrics : monitorMetrics;

  function changeType(t: "server" | "monitor") {
    setTargetType(t);
    setTargetId((t === "server" ? servers : monitors)[0]?.id ?? "");
    setMetric(t === "server" ? "cpu_percent" : "status_down");
  }

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: typeof errors = {};
    if (!name.trim()) next.name = "Give the rule a name.";
    const t = Number(threshold);
    if (needsThreshold(metric)) {
      if (threshold === "" || Number.isNaN(t)) next.threshold = "Enter a number.";
      else if (metric.endsWith("percent") && (t < 0 || t > 100)) next.threshold = "Use a value between 0 and 100.";
      else if (metric === "response_time_ms" && (t <= 0 || t > 60000)) next.threshold = "Use a value between 1 and 60000 ms.";
    }
    setErrors(next);
    if (Object.keys(next).length) return;
    setSaving(true);
    try {
      const rule = await createRule(
        {
          name: name.trim(),
          target_type: targetType,
          server_id: targetType === "server" ? targetId : null,
          monitor_id: targetType === "monitor" ? targetId : null,
          metric,
          operator,
          threshold: needsThreshold(metric) ? t : null,
          aggregation: "avg",
          window_seconds: Number(windowMin) * 60,
          for_seconds: 0,
          severity,
        },
        targets.find((x) => x.id === targetId)?.name ?? "",
      );
      onCreate(rule);
    } catch (err) {
      const f = err instanceof ApiError ? err.fields : {};
      setErrors({ name: f.name, threshold: f.threshold, form: f.name || f.threshold ? undefined : err instanceof Error ? err.message : "Could not create the rule." });
      return;
    } finally {
      setSaving(false);
    }
    setOpen(false);
    setName("");
    setErrors({});
  }

  return (
    <Sheet open={open} onOpenChange={setOpen}>
      <SheetTrigger asChild>
        <Button size="sm"><Plus /> New rule</Button>
      </SheetTrigger>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        <div className="border-b p-6">
          <SheetTitle>New alert rule</SheetTitle>
          <SheetDescription className="mt-1">Get notified when a server or application crosses a limit.</SheetDescription>
        </div>
        <form onSubmit={submit} noValidate className="space-y-5 p-6">
          <Row label="Name" htmlFor="rule-name" error={errors.name}>
            <Input id="rule-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Database CPU high" aria-invalid={!!errors.name} />
          </Row>
          <div className="grid grid-cols-2 gap-4">
            <Row label="Watch" htmlFor="rule-type">
              <Select value={targetType} onValueChange={(v) => changeType(v as "server" | "monitor")}>
                <SelectTrigger id="rule-type" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="server">A server</SelectItem>
                  <SelectItem value="monitor">An application</SelectItem>
                </SelectContent>
              </Select>
            </Row>
            <Row label={targetType === "server" ? "Server" : "Application"} htmlFor="rule-target">
              <Select value={targetId} onValueChange={setTargetId}>
                <SelectTrigger id="rule-target" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {targets.map((t) => <SelectItem key={t.id} value={t.id}>{t.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </Row>
          </div>
          <Row label="When" htmlFor="rule-metric">
            <Select value={metric} onValueChange={(v) => setMetric(v as RuleMetric)}>
              <SelectTrigger id="rule-metric" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                {metrics.map((m) => <SelectItem key={m} value={m}>{metricLabel[m]}</SelectItem>)}
              </SelectContent>
            </Select>
          </Row>
          {needsThreshold(metric) && (
            <div className="grid grid-cols-3 gap-3">
              <Row label="Is" htmlFor="rule-op">
                <Select value={operator} onValueChange={(v) => setOperator(v as RuleOperator)}>
                  <SelectTrigger id="rule-op" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    <SelectItem value="gt">above</SelectItem>
                    <SelectItem value="gte">at least</SelectItem>
                    <SelectItem value="lt">below</SelectItem>
                    <SelectItem value="lte">at most</SelectItem>
                  </SelectContent>
                </Select>
              </Row>
              <Row label={metric === "response_time_ms" ? "ms" : "%"} htmlFor="rule-threshold" error={errors.threshold}>
                <Input id="rule-threshold" type="number" value={threshold} onChange={(e) => setThreshold(e.target.value)} aria-invalid={!!errors.threshold} />
              </Row>
              <Row label="Averaged over" htmlFor="rule-window">
                <Select value={windowMin} onValueChange={setWindowMin}>
                  <SelectTrigger id="rule-window" className="w-full"><SelectValue /></SelectTrigger>
                  <SelectContent>
                    {["1", "5", "15", "60"].map((w) => <SelectItem key={w} value={w}>{w} min</SelectItem>)}
                  </SelectContent>
                </Select>
              </Row>
            </div>
          )}
          <Row label="Severity" htmlFor="rule-sev">
            <Select value={severity} onValueChange={(v) => setSeverity(v as AlertSeverity)}>
              <SelectTrigger id="rule-sev" className="w-full"><SelectValue /></SelectTrigger>
              <SelectContent>
                <SelectItem value="critical">Critical (opens an incident)</SelectItem>
                <SelectItem value="warning">Warning</SelectItem>
                <SelectItem value="info">Info</SelectItem>
              </SelectContent>
            </Select>
          </Row>
          {errors.form && <p className="text-bad text-sm" role="alert">{errors.form}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? "Creating…" : "Create rule"}</Button>
          </div>
        </form>
      </SheetContent>
    </Sheet>
  );
}
