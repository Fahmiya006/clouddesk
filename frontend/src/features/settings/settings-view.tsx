"use client";

import { useState } from "react";
import { Check, Copy, KeyRound, Loader2, Trash2 } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Switch } from "@/components/ui/switch";
import { timeAgo } from "@/lib/format";
import { USE_API } from "@/lib/config";
import { updateOrgName, updateProfile } from "@/services/actions";
import { PlanPicker } from "@/features/billing/plan-picker";
import type { ApiKey, Billing, Settings } from "@/types/monitoring";
import { AwsIntegration } from "./aws-integration";

const sections = [
  { id: "profile", label: "Profile" },
  { id: "organization", label: "Organization" },
  { id: "plan", label: "Plan" },
  { id: "notifications", label: "Notifications" },
  { id: "api-keys", label: "API keys" },
  { id: "aws", label: "AWS & Terraform" },
  { id: "password", label: "Password" },
];

function Field({ id, label, hint, error, children }: { id: string; label: string; hint?: string; error?: string; children: React.ReactNode }) {
  return (
    <div className="space-y-1.5">
      <label htmlFor={id} className="text-sm font-medium">{label}</label>
      {children}
      {error ? <p className="text-bad text-xs">{error}</p> : hint && <p className="text-muted-foreground text-xs">{hint}</p>}
    </div>
  );
}

// Save button that shows "Saving…" then "Saved". Pass the API call to save();
// if it fails, `error` holds the message.
function useSave() {
  const [state, setState] = useState<"idle" | "saving" | "saved">("idle");
  const [error, setError] = useState<string | null>(null);
  async function save(action: () => Promise<void> = () => new Promise((r) => setTimeout(r, 600))) {
    setState("saving");
    setError(null);
    try {
      await action();
      setState("saved");
      setTimeout(() => setState("idle"), 1800);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not save.");
      setState("idle");
    }
  }
  const button = (disabled = false) => (
    <Button size="sm" type="submit" disabled={disabled || state === "saving"}>
      {state === "saving" ? <Loader2 className="animate-spin" /> : state === "saved" ? <Check /> : null}
      {state === "saved" ? "Saved" : "Save changes"}
    </Button>
  );
  return { save, button, error };
}

// `soon`: the backend doesn't support this section yet, so it's shown read-only.
function SettingsCard({ id, title, description, children, footer, onSubmit, soon = false }: { id: string; title: string; description: string; children: React.ReactNode; footer?: React.ReactNode; onSubmit?: (e: React.FormEvent) => void; soon?: boolean }) {
  const body = (
    <>
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          {title}
          {soon && <Badge variant="outline" className="text-muted-foreground font-normal">Coming soon</Badge>}
        </CardTitle>
        <CardDescription>{description}</CardDescription>
      </CardHeader>
      <fieldset disabled={soon} className={soon ? "space-y-4 opacity-60" : "contents"}>
        <CardContent className="space-y-4">{children}</CardContent>
        {footer && <CardFooter className="justify-end border-t pt-4">{footer}</CardFooter>}
      </fieldset>
    </>
  );
  return (
    <Card id={id} className="scroll-mt-24">
      {onSubmit ? <form onSubmit={onSubmit} noValidate className="flex flex-col gap-5">{body}</form> : body}
    </Card>
  );
}

export function SettingsView({ settings, billing }: { settings: Settings; billing: Billing }) {
  // Profile
  const [profile, setProfile] = useState(settings.profile);
  const profileSave = useSave();
  const [profileError, setProfileError] = useState<string | null>(null);

  // Organization
  const [orgName, setOrgName] = useState(settings.organization.name);
  const orgSave = useSave();

  // Notifications
  const [notif, setNotif] = useState(settings.notifications);
  const [slackUrl, setSlackUrl] = useState("");
  const [slackError, setSlackError] = useState<string | null>(null);
  const notifSave = useSave();

  // API keys
  const [keys, setKeys] = useState<ApiKey[]>(settings.api_keys);
  const [keyName, setKeyName] = useState("");
  const [newKey, setNewKey] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);

  // Password
  const [pw, setPw] = useState({ current: "", next: "", confirm: "" });
  const [pwError, setPwError] = useState<string | null>(null);
  const pwSave = useSave();

  function createKey(e: React.FormEvent) {
    e.preventDefault();
    if (!keyName.trim()) return;
    const bytes = crypto.getRandomValues(new Uint8Array(18));
    const secret = "cd_live_" + Array.from(bytes, (b) => b.toString(16).padStart(2, "0")).join("");
    setKeys((k) => [{ id: `key-${k.length + 10}`, name: keyName.trim(), prefix: secret.slice(0, 12), created_at: new Date().toISOString(), last_used_at: null }, ...k]);
    setNewKey(secret); // shown once; the server only stores a hash
    setKeyName("");
  }

  return (
    <>
      <PageHeader title="Settings" description="Your profile, organization, notifications and access keys." />
      <div className="grid gap-6 lg:grid-cols-[180px_1fr]">
        <nav aria-label="Settings sections" className="hidden lg:block">
          <ul className="sticky top-24 space-y-0.5">
            {sections.map((s) => (
              <li key={s.id}>
                <a href={`#${s.id}`} className="text-muted-foreground hover:bg-secondary hover:text-foreground block rounded-md px-3 py-1.5 text-sm">{s.label}</a>
              </li>
            ))}
          </ul>
        </nav>

        <div className="max-w-3xl space-y-4">
          <SettingsCard
            id="profile"
            title="Profile"
            description="How you appear to your team."
            onSubmit={(e) => { e.preventDefault(); if (!profile.full_name.trim()) return setProfileError("Name can't be empty."); setProfileError(null); profileSave.save(() => updateProfile(profile.full_name.trim())); }}
            footer={profileSave.button()}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="full-name" label="Full name" error={profileError ?? profileSave.error ?? undefined}>
                <Input id="full-name" value={profile.full_name} maxLength={100} onChange={(e) => setProfile({ ...profile, full_name: e.target.value })} />
              </Field>
              <Field id="email" label="Email" hint="Contact an owner to change your email.">
                <Input id="email" value={profile.email} disabled />
              </Field>
            </div>
            <Field id="tz" label="Time zone" hint="Charts and timestamps use this.">
              <Select value={profile.timezone} onValueChange={(v) => setProfile({ ...profile, timezone: v })}>
                <SelectTrigger id="tz" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {["UTC", "Asia/Kolkata", "Asia/Dubai", "Europe/London", "Europe/Berlin", "America/New_York", "America/Los_Angeles"].map((z) => (
                    <SelectItem key={z} value={z}>{z.replace("_", " ")}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            </Field>
          </SettingsCard>

          <SettingsCard
            id="organization"
            title="Organization"
            description="Shared by everyone in your team."
            onSubmit={(e) => { e.preventDefault(); if (orgName.trim()) orgSave.save(() => updateOrgName(orgName.trim())); }}
            footer={orgSave.button(!orgName.trim())}
          >
            <div className="grid gap-4 sm:grid-cols-2">
              <Field id="org-name" label="Name" error={orgSave.error ?? undefined}>
                <Input id="org-name" value={orgName} maxLength={100} onChange={(e) => setOrgName(e.target.value)} />
              </Field>
              <Field id="org-slug" label="URL name" hint="Used in links. Can't be changed.">
                <Input id="org-slug" value={settings.organization.slug} disabled className="font-mono" />
              </Field>
            </div>
          </SettingsCard>

          <SettingsCard id="plan" title="Plan" description="The Free plan covers up to 3 servers. Upgrade for more.">
            <PlanPicker billing={billing} myRole={settings.my_role} />
          </SettingsCard>

          <SettingsCard
            id="notifications"
            soon={USE_API}
            title="Notifications"
            description="Where alerts are sent."
            onSubmit={(e) => {
              e.preventDefault();
              if (slackUrl && !/^https:\/\/hooks\.slack\.com\/services\/[\w/]+$/.test(slackUrl.trim())) return setSlackError("Paste a Slack incoming webhook URL (https://hooks.slack.com/services/…).");
              setSlackError(null);
              if (slackUrl) { setNotif({ ...notif, slack_webhook_set: true }); setSlackUrl(""); }
              notifSave.save();
            }}
            footer={notifSave.button()}
          >
            <div className="flex items-center justify-between gap-4">
              <div>
                <label htmlFor="n-email" className="text-sm font-medium">Email alerts</label>
                <p className="text-muted-foreground text-xs">Send alerts to every member&apos;s email.</p>
              </div>
              <Switch id="n-email" checked={notif.email} onCheckedChange={(v) => setNotif({ ...notif, email: v })} />
            </div>
            <div className="flex items-center justify-between gap-4">
              <div>
                <label htmlFor="n-daily" className="text-sm font-medium">Daily summary</label>
                <p className="text-muted-foreground text-xs">One email each morning with yesterday&apos;s uptime and incidents.</p>
              </div>
              <Switch id="n-daily" checked={notif.daily_summary} onCheckedChange={(v) => setNotif({ ...notif, daily_summary: v })} />
            </div>
            <Field id="n-level" label="Notify me about">
              <Select value={notif.notify_on} onValueChange={(v) => setNotif({ ...notif, notify_on: v as typeof notif.notify_on })}>
                <SelectTrigger id="n-level" className="w-full sm:w-72"><SelectValue /></SelectTrigger>
                <SelectContent>
                  <SelectItem value="critical">Critical alerts only</SelectItem>
                  <SelectItem value="warning">Warning and critical</SelectItem>
                  <SelectItem value="all">Everything</SelectItem>
                </SelectContent>
              </Select>
            </Field>
            <Field
              id="slack"
              label="Slack webhook"
              error={slackError ?? undefined}
              hint={notif.slack_webhook_set ? "A webhook is saved. Paste a new one to replace it." : "Alerts are posted to the channel this webhook belongs to."}
            >
              <Input id="slack" type="url" placeholder={notif.slack_webhook_set ? "•••••••• (saved)" : "https://hooks.slack.com/services/…"} value={slackUrl} onChange={(e) => setSlackUrl(e.target.value)} autoComplete="off" />
            </Field>
          </SettingsCard>

          <SettingsCard id="api-keys" soon={USE_API} title="API keys" description="For scripts and other tools that read your CloudDesk data. Treat them like passwords.">
            {newKey && (
              <div className="border-ok/30 bg-ok/8 rounded-md border p-3">
                <p className="text-sm font-medium">Copy your new key now. You won&apos;t see it again.</p>
                <div className="mt-2 flex items-center gap-2">
                  <code className="bg-background flex-1 overflow-x-auto rounded border px-2 py-1.5 font-mono text-xs">{newKey}</code>
                  <Button variant="outline" size="icon-sm" aria-label="Copy key" onClick={async () => { await navigator.clipboard?.writeText(newKey).catch(() => {}); setCopied(true); setTimeout(() => setCopied(false), 1500); }}>
                    {copied ? <Check className="text-ok" /> : <Copy />}
                  </Button>
                </div>
                <Button variant="ghost" size="sm" className="mt-2" onClick={() => setNewKey(null)}>I&apos;ve saved it</Button>
              </div>
            )}
            <form onSubmit={createKey} className="flex gap-2">
              <label htmlFor="key-name" className="sr-only">Key name</label>
              <Input id="key-name" placeholder="Key name, e.g. Backup script" value={keyName} maxLength={60} onChange={(e) => setKeyName(e.target.value)} />
              <Button type="submit" variant="outline" disabled={!keyName.trim()}><KeyRound /> Create key</Button>
            </form>
            <ul className="divide-y rounded-md border">
              {keys.length === 0 && <li className="text-muted-foreground p-3 text-sm">No keys yet.</li>}
              {keys.map((k) => (
                <li key={k.id} className="flex items-center justify-between gap-3 p-3">
                  <div className="min-w-0">
                    <p className="text-sm font-medium">{k.name}</p>
                    <p className="text-muted-foreground text-xs" suppressHydrationWarning>
                      <span className="font-mono">{k.prefix}…</span> · created {timeAgo(k.created_at)} · {k.last_used_at ? `used ${timeAgo(k.last_used_at)}` : "never used"}
                    </p>
                  </div>
                  <Button variant="ghost" size="icon-sm" aria-label={`Revoke ${k.name}`} onClick={() => setKeys((ks) => ks.filter((x) => x.id !== k.id))}>
                    <Trash2 />
                  </Button>
                </li>
              ))}
            </ul>
          </SettingsCard>

          <AwsIntegration canEdit={settings.my_role !== "viewer"} />

          <SettingsCard
            id="password"
            soon={USE_API}
            title="Password"
            description="Changing it signs you out on other devices."
            onSubmit={(e) => {
              e.preventDefault();
              if (!pw.current) return setPwError("Enter your current password.");
              if (pw.next.length < 10) return setPwError("New password must be at least 10 characters.");
              if (pw.next !== pw.confirm) return setPwError("New passwords don't match.");
              setPwError(null);
              setPw({ current: "", next: "", confirm: "" });
              pwSave.save();
            }}
            footer={pwSave.button()}
          >
            <div className="grid gap-4 sm:grid-cols-3">
              <Field id="pw-current" label="Current">
                <Input id="pw-current" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} />
              </Field>
              <Field id="pw-new" label="New">
                <Input id="pw-new" type="password" autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} />
              </Field>
              <Field id="pw-confirm" label="Confirm new">
                <Input id="pw-confirm" type="password" autoComplete="new-password" value={pw.confirm} onChange={(e) => setPw({ ...pw, confirm: e.target.value })} />
              </Field>
            </div>
            {pwError && <p className="text-bad text-xs">{pwError}</p>}
          </SettingsCard>
        </div>
      </div>
    </>
  );
}
