"use client";

import { useState } from "react";
import { Plus, ShieldCheck } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { checkMonitorUrl } from "@/lib/validation/monitor-url";
import { ApiError } from "@/lib/api/errors";
import type { CheckInterval, MonitorCreate } from "@/types/monitoring";

const intervals: { value: CheckInterval; label: string }[] = [
  { value: 60, label: "Every minute" },
  { value: 300, label: "Every 5 minutes" },
  { value: 600, label: "Every 10 minutes" },
  { value: 1800, label: "Every 30 minutes" },
];

type Errors = Partial<Record<"name" | "url" | "timeout" | "codes" | "form", string>>;

function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      {children}
      {error ? (
        <p id={`${id}-error`} className="text-bad text-xs">{error}</p>
      ) : (
        hint && <p className="text-muted-foreground text-xs">{hint}</p>
      )}
    </div>
  );
}

// Form to register an application URL for health checks.
export function AddApplicationSheet({ onCreate }: { onCreate: (input: MonitorCreate) => Promise<void> }) {
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("");
  const [url, setUrl] = useState("https://");
  const [method, setMethod] = useState<"GET" | "HEAD">("GET");
  const [interval, setInterval] = useState<CheckInterval>(300);
  const [timeout, setTimeoutSec] = useState("10");
  const [codes, setCodes] = useState("200");
  const [errors, setErrors] = useState<Errors>({});

  function reset() {
    setName(""); setUrl("https://"); setMethod("GET"); setInterval(300); setTimeoutSec("10"); setCodes("200"); setErrors({});
  }

  const [saving, setSaving] = useState(false);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    const next: Errors = {};
    if (!name.trim()) next.name = "Give the application a name.";
    else if (name.trim().length > 100) next.name = "Keep the name under 100 characters.";
    const urlError = checkMonitorUrl(url);
    if (urlError) next.url = urlError;
    const t = Number(timeout);
    if (!Number.isInteger(t) || t < 1 || t > 30) next.timeout = "Timeout must be between 1 and 30 seconds.";
    const codeList = codes.split(",").map((c) => c.trim()).filter(Boolean).map(Number);
    if (codeList.length > 10 || codeList.some((c) => !Number.isInteger(c) || c < 100 || c > 599))
      next.codes = "Use up to 10 status codes between 100 and 599, separated by commas.";
    setErrors(next);
    if (Object.keys(next).length) return;

    setSaving(true);
    try {
      await onCreate({
        name: name.trim(),
        url: url.trim(),
        method,
        interval_seconds: interval,
        timeout_seconds: t,
        expected_status_codes: codeList,
      });
      reset();
      setOpen(false);
    } catch (err) {
      // e.g. the backend refused the URL (private address) or a name is taken
      const f = err instanceof ApiError ? err.fields : {};
      setErrors({
        name: f.name,
        url: f.url,
        timeout: f.timeout_seconds,
        codes: f.expected_status_codes,
        form: Object.keys(f).length ? undefined : err instanceof Error ? err.message : "Could not add the application.",
      });
    } finally {
      setSaving(false);
    }
  }

  return (
    <Sheet open={open} onOpenChange={(o) => { setOpen(o); if (!o) reset(); }}>
      <SheetTrigger asChild>
        <Button size="sm"><Plus /> Add application</Button>
      </SheetTrigger>
      <SheetContent className="w-full gap-0 overflow-y-auto sm:max-w-md">
        <div className="border-b p-6">
          <SheetTitle>Add an application</SheetTitle>
          <SheetDescription className="mt-1">We&apos;ll send an HTTP request on a schedule and record the status and response time.</SheetDescription>
        </div>
        <form onSubmit={submit} noValidate className="space-y-5 p-6">
          <Field id="app-name" label="Name" error={errors.name}>
            <Input id="app-name" value={name} onChange={(e) => setName(e.target.value)} placeholder="Checkout API" aria-invalid={!!errors.name} />
          </Field>
          <Field id="app-url" label="URL" hint="Public http(s) address. Internal and private network addresses are blocked." error={errors.url}>
            <Input id="app-url" value={url} onChange={(e) => setUrl(e.target.value)} placeholder="https://example.com/health" aria-invalid={!!errors.url} inputMode="url" autoComplete="off" />
          </Field>
          <div className="grid grid-cols-2 gap-4">
            <Field id="app-method" label="Method">
              <Select value={method} onValueChange={(v) => setMethod(v as "GET" | "HEAD")}>
                <SelectTrigger id="app-method" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="GET">GET</SelectItem>
                  <SelectItem value="HEAD">HEAD</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field id="app-interval" label="Check interval">
              <Select value={String(interval)} onValueChange={(v) => setInterval(Number(v) as CheckInterval)}>
                <SelectTrigger id="app-interval" className="w-full"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {intervals.map((i) => <SelectItem key={i.value} value={String(i.value)}>{i.label}</SelectItem>)}
                </SelectContent>
              </Select>
            </Field>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <Field id="app-timeout" label="Timeout (seconds)" error={errors.timeout}>
              <Input id="app-timeout" type="number" min={1} max={30} value={timeout} onChange={(e) => setTimeoutSec(e.target.value)} aria-invalid={!!errors.timeout} />
            </Field>
            <Field id="app-codes" label="Expected status" hint="e.g. 200, 204" error={errors.codes}>
              <Input id="app-codes" value={codes} onChange={(e) => setCodes(e.target.value)} aria-invalid={!!errors.codes} />
            </Field>
          </div>
          <p className="text-muted-foreground flex items-start gap-2 rounded-md border p-3 text-xs">
            <ShieldCheck className="text-ok mt-px size-4 shrink-0" />
            The server checks the URL again, including the IP address it resolves to, before every request.
          </p>
          {errors.form && <p className="text-bad text-sm" role="alert">{errors.form}</p>}
          <div className="flex justify-end gap-2 pt-2">
            <Button type="button" variant="ghost" onClick={() => setOpen(false)}>Cancel</Button>
            <Button type="submit" disabled={saving}>{saving ? "Adding…" : "Add application"}</Button>
          </div>
        </form>
      </SheetContent>
    </Sheet>
  );
}
