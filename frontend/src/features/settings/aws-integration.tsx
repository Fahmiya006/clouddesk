"use client";

import { useState } from "react";
import { Check, Cloud, Copy, Database, KeyRound, Loader2, Play, Plus, Server, ShieldCheck, Terminal } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Switch } from "@/components/ui/switch";
import { orgFetch } from "@/lib/api/client";
import { USE_API } from "@/lib/config";
import { cn } from "@/lib/utils";

// ---------- Types (backend: app/modules/aws/schemas.py) ----------

type Ec2 = {
  instance_id: string; name: string | null; instance_type: string; state: string; region: string;
  availability_zone: string | null; private_ip: string | null; public_ip: string | null; platform: string;
  launch_time: string | null; tags: Record<string, string>; cpu_utilization_percent: number | null; monitored: boolean;
};
type Rds = {
  db_instance_id: string; engine: string; engine_version: string; instance_class: string; status: string;
  region: string; multi_az: boolean; storage_gb: number; endpoint: string | null;
};
type Discovery = {
  mode: "demo" | "live"; account_id: string; account_alias: string | null; synced_at: string;
  summary: { ec2_total: number; ec2_running: number; ec2_monitored: number; rds_total: number; regions: string[] };
  ec2: Ec2[]; rds: Rds[]; warnings: string[];
};

// ---------- Snippets ----------

export const IAM_POLICY = `{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "CloudDeskReadOnlyDiscovery",
      "Effect": "Allow",
      "Action": [
        "ec2:DescribeInstances",
        "ec2:DescribeRegions",
        "rds:DescribeDBInstances",
        "cloudwatch:GetMetricData"
      ],
      "Resource": "*"
    }
  ]
}`;

const apiUrl = () => (typeof window === "undefined" ? "https://clouddesk.example.com" : window.location.origin);

const tfvars = (hosts: string[] = ["web-1"]) => `aws_region        = "us-east-1"
clouddesk_api_url = "${apiUrl()}"
agent_package     = "git+https://github.com/YOUR_USER/clouddesk.git@main#subdirectory=agent"

hosts = {
${hosts.map((h) => `  "${h}" = {}`).join("\n")}
}

# One key per host (Servers > Add server, same name). Keep this file out of git.
agent_keys = {
${hosts.map((h) => `  "${h}" = "cd_agent_..."`).join("\n")}
}`;

const MODULE_BLOCK = `module "clouddesk_agent" {
  source = "./infra/terraform/modules/clouddesk-agent-host"

  name              = "web-1"
  instance_type     = "t3.micro"           # Free Tier eligible
  clouddesk_api_url = var.clouddesk_api_url
  agent_key         = var.web_1_agent_key   # sensitive, stored in SSM SecureString
  agent_package     = var.agent_package
}`;

const COMMANDS = `cd infra/terraform
cp terraform.tfvars.example terraform.tfvars   # fill in URL, hosts and agent keys
terraform init
terraform plan
terraform apply        # instances report to CloudDesk ~2 minutes after boot
terraform destroy      # when you're done (stops all AWS charges)`;

// ---------- Small building blocks ----------

function CodeBlock({ code, label }: { code: string; label: string }) {
  const [copied, setCopied] = useState(false);
  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked (plain http): the text is still selectable.
    }
  };
  return (
    <div className="bg-background overflow-hidden rounded-lg border">
      <div className="bg-secondary/40 flex items-center border-b px-3 py-1">
        <span className="text-muted-foreground font-mono text-[11px]">{label}</span>
        <Button variant="ghost" size="sm" className="ml-auto h-7" onClick={copy} aria-label={`Copy ${label}`}>
          {copied ? <Check className="text-ok" /> : <Copy />}
          <span className="text-xs">{copied ? "Copied" : "Copy"}</span>
        </Button>
      </div>
      <pre className="max-h-80 overflow-auto p-3 font-mono text-xs leading-relaxed">{code}</pre>
    </div>
  );
}

const TABS = [
  { id: "demo", label: "Demo account sync", icon: Play },
  { id: "connect", label: "Connect AWS account", icon: KeyRound },
  { id: "terraform", label: "Terraform", icon: Terminal },
] as const;
type Tab = (typeof TABS)[number]["id"];

// ---------- The section ----------

export function AwsIntegration({ canEdit }: { canEdit: boolean }) {
  const [tab, setTab] = useState<Tab>("demo");
  const [result, setResult] = useState<Discovery | null>(null);

  return (
    <Card id="aws" className="scroll-mt-24">
      <CardHeader>
        <CardTitle className="flex items-center gap-2">
          <Cloud className="size-4" /> AWS &amp; Terraform Integration
          <Badge variant="outline" className="text-ok border-ok/30 font-normal">Free</Badge>
        </CardTitle>
        <CardDescription>
          Discover EC2 instances and RDS databases, then provision monitored servers with Terraform. Try the demo account first: it needs no AWS account.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-5">
        <div role="tablist" aria-label="AWS integration" className="bg-secondary/50 inline-flex flex-wrap gap-1 rounded-lg p-1">
          {TABS.map((t) => (
            <button
              key={t.id}
              role="tab"
              type="button"
              aria-selected={tab === t.id}
              onClick={() => setTab(t.id)}
              className={cn(
                "inline-flex items-center gap-1.5 rounded-md px-3 py-1.5 text-sm",
                tab === t.id ? "bg-background shadow-sm" : "text-muted-foreground hover:text-foreground",
              )}
            >
              <t.icon className="size-3.5" /> {t.label}
            </button>
          ))}
        </div>

        <div role="tabpanel">
          {tab === "demo" && <DemoSync onResult={setResult} />}
          {tab === "connect" && <ConnectAccount canEdit={canEdit} onResult={setResult} />}
          {tab === "terraform" && <TerraformSnippets hosts={result?.ec2.filter((i) => i.state === "running" && !i.monitored).map((i) => i.name ?? i.instance_id).slice(0, 3)} />}
        </div>

        {result && tab !== "terraform" && <DiscoveryResults result={result} canEdit={canEdit} onLinked={(id) => setResult(markMonitored(result, id))} />}
      </CardContent>
    </Card>
  );
}

function markMonitored(r: Discovery, instanceId: string): Discovery {
  const ec2 = r.ec2.map((i) => (i.instance_id === instanceId ? { ...i, monitored: true } : i));
  return { ...r, ec2, summary: { ...r.summary, ec2_monitored: ec2.filter((i) => i.monitored).length } };
}

function DemoSync({ onResult }: { onResult: (r: Discovery) => void }) {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run() {
    setBusy(true);
    setError(null);
    try {
      onResult(USE_API ? await orgFetch<Discovery>("/integrations/aws/demo-sync", { method: "POST" }) : offlineDemo());
    } catch (e) {
      setError(e instanceof Error ? e.message : "Sync failed.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-3">
      <p className="text-muted-foreground text-sm">
        Runs discovery against a built-in sample AWS account (8 EC2 instances, 3 RDS databases in two regions). Nothing is sent to AWS and nothing costs money.
      </p>
      <Button onClick={run} disabled={busy}>
        {busy ? <Loader2 className="animate-spin" /> : <Play />} Run demo AWS account sync
      </Button>
      {error && <p className="text-bad text-sm">{error}</p>}
    </div>
  );
}

const COMMON_REGIONS = ["us-east-1", "us-east-2", "us-west-2", "eu-west-1", "eu-central-1", "ap-south-1", "ap-southeast-1", "ap-northeast-1"];

function ConnectAccount({ canEdit, onResult }: { canEdit: boolean; onResult: (r: Discovery) => void }) {
  const [accessKey, setAccessKey] = useState("");
  const [secret, setSecret] = useState("");
  const [regions, setRegions] = useState<string[]>(["us-east-1"]);
  const [cloudwatch, setCloudwatch] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(e: React.FormEvent) {
    e.preventDefault();
    if (!USE_API) return setError("Connecting a real account needs the CloudDesk backend. Use the demo sync instead.");
    setBusy(true);
    setError(null);
    try {
      const r = await orgFetch<Discovery>("/integrations/aws/discover", {
        method: "POST",
        json: { access_key_id: accessKey.trim(), secret_access_key: secret.trim(), regions, include_cloudwatch: cloudwatch },
      });
      onResult(r);
      setSecret(""); // don't keep the secret around in the page
    } catch (err) {
      setError(err instanceof Error ? err.message : "Discovery failed.");
    } finally {
      setBusy(false);
    }
  }

  const toggle = (r: string) => setRegions((cur) => (cur.includes(r) ? cur.filter((x) => x !== r) : cur.length >= 5 ? cur : [...cur, r]));

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      <form onSubmit={submit} className="space-y-4" autoComplete="off">
        <div className="border-ok/30 bg-ok/5 flex gap-2 rounded-lg border p-3 text-xs">
          <ShieldCheck className="text-ok size-4 shrink-0" />
          <p>
            Use an IAM user with the <strong>read-only</strong> policy on the right. Keys are used for this one request over HTTPS and are <strong>never stored or logged</strong>.
          </p>
        </div>
        <label className="block space-y-1.5 text-sm">
          <span className="font-medium">Access key ID</span>
          <Input value={accessKey} onChange={(e) => setAccessKey(e.target.value)} placeholder="AKIA…" spellCheck={false} disabled={!canEdit} />
        </label>
        <label className="block space-y-1.5 text-sm">
          <span className="font-medium">Secret access key</span>
          <Input type="password" value={secret} onChange={(e) => setSecret(e.target.value)} autoComplete="new-password" disabled={!canEdit} />
        </label>
        <fieldset className="space-y-1.5 text-sm" disabled={!canEdit}>
          <legend className="font-medium">Regions (up to 5)</legend>
          <div className="flex flex-wrap gap-1.5">
            {COMMON_REGIONS.map((r) => (
              <button key={r} type="button" onClick={() => toggle(r)} aria-pressed={regions.includes(r)}
                className={cn("rounded-md border px-2 py-1 font-mono text-xs", regions.includes(r) ? "border-primary bg-primary/10 text-primary" : "text-muted-foreground")}>
                {r}
              </button>
            ))}
          </div>
        </fieldset>
        <label className="flex items-center justify-between gap-3 text-sm">
          <span>
            <span className="font-medium">CPU from CloudWatch</span>
            <span className="text-muted-foreground block text-xs">GetMetricData is billed by AWS beyond the free tier (fractions of a cent per sync).</span>
          </span>
          <Switch checked={cloudwatch} onCheckedChange={setCloudwatch} disabled={!canEdit} />
        </label>
        {error && <p className="text-bad text-sm">{error}</p>}
        <Button type="submit" disabled={!canEdit || busy || !accessKey || !secret || regions.length === 0}>
          {busy ? <Loader2 className="animate-spin" /> : <Cloud />} Discover resources
        </Button>
        {!canEdit && <p className="text-muted-foreground text-xs">Viewers can run the demo sync; members and above can connect an account.</p>}
      </form>
      <div className="space-y-2">
        <p className="text-sm font-medium">Read-only IAM policy</p>
        <CodeBlock code={IAM_POLICY} label="clouddesk-readonly-policy.json" />
        <p className="text-muted-foreground text-xs">
          Or let Terraform create this user: set <code>create_readonly_discovery_user = true</code> in <code>infra/terraform</code>.
        </p>
      </div>
    </div>
  );
}

function TerraformSnippets({ hosts }: { hosts?: string[] }) {
  return (
    <div className="space-y-4">
      <p className="text-muted-foreground text-sm">
        <code>infra/terraform/</code> creates EC2 instances (Amazon Linux 2023, t3.micro, encrypted disk, IMDSv2, no inbound ports) whose boot script installs the CloudDesk agent, reads its key from SSM Parameter Store and starts reporting. Everything fits the AWS Free Tier.
      </p>
      <div className="grid gap-4 lg:grid-cols-2">
        <CodeBlock code={tfvars(hosts?.length ? hosts : undefined)} label="terraform.tfvars" />
        <CodeBlock code={COMMANDS} label="bash" />
      </div>
      <CodeBlock code={MODULE_BLOCK} label="main.tf (use the module from your own Terraform)" />
    </div>
  );
}

function DiscoveryResults({ result: r, canEdit, onLinked }: { result: Discovery; canEdit: boolean; onLinked: (instanceId: string) => void }) {
  const [linking, setLinking] = useState<string | null>(null);
  const [newKey, setNewKey] = useState<{ name: string; key: string } | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function monitor(i: Ec2) {
    setError(null);
    if (!USE_API || r.mode === "demo") {
      onLinked(i.instance_id); // demo: show the flow without creating anything
      return;
    }
    setLinking(i.instance_id);
    try {
      const name = (i.name ?? i.instance_id).replace(/[^\w .-]/g, "-").slice(0, 100);
      const created = await orgFetch<{ agent_key: string }>("/servers", {
        method: "POST",
        json: { name, tags: ["aws", `aws-${i.instance_id}`, i.region] },
      });
      setNewKey({ name, key: created.agent_key });
      onLinked(i.instance_id);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Could not add the server.");
    } finally {
      setLinking(null);
    }
  }

  const stat = (label: string, value: string | number, Icon: typeof Server) => (
    <div className="rounded-lg border p-3">
      <p className="text-muted-foreground flex items-center gap-1.5 text-xs"><Icon className="size-3.5" />{label}</p>
      <p className="mt-1 text-lg font-semibold">{value}</p>
    </div>
  );

  return (
    <div className="space-y-4 border-t pt-5">
      <div className="flex flex-wrap items-center gap-2 text-sm">
        <Badge variant={r.mode === "demo" ? "secondary" : "default"}>{r.mode === "demo" ? "Demo account" : "Live account"}</Badge>
        <span className="font-mono">{r.account_id}</span>
        {r.account_alias && <span className="text-muted-foreground">({r.account_alias})</span>}
        <span className="text-muted-foreground ml-auto text-xs" suppressHydrationWarning>Synced {new Date(r.synced_at).toLocaleTimeString()}</span>
      </div>
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        {stat("EC2 instances", r.summary.ec2_total, Server)}
        {stat("Running", r.summary.ec2_running, Play)}
        {stat("Monitored by CloudDesk", `${r.summary.ec2_monitored}/${r.summary.ec2_total}`, ShieldCheck)}
        {stat("RDS databases", r.summary.rds_total, Database)}
      </div>
      {r.warnings.map((w) => <p key={w} className="text-warn text-xs">⚠ {w}</p>)}
      {error && <p className="text-bad text-sm">{error}</p>}
      {newKey && (
        <div className="border-primary/30 bg-primary/5 space-y-2 rounded-lg border p-3 text-sm">
          <p><strong>{newKey.name}</strong> was added. Its agent key is shown once: put it in <code>agent_keys</code> in terraform.tfvars, or install the agent on the instance.</p>
          <CodeBlock code={newKey.key} label="agent key" />
        </div>
      )}

      <div className="overflow-x-auto rounded-lg border">
        <table className="w-full text-sm">
          <thead className="bg-secondary/40 text-muted-foreground text-left text-xs">
            <tr>
              <th className="px-3 py-2 font-medium">Instance</th>
              <th className="px-3 py-2 font-medium">Type</th>
              <th className="px-3 py-2 font-medium">State</th>
              <th className="px-3 py-2 font-medium">Region</th>
              <th className="px-3 py-2 text-right font-medium">CPU (1h)</th>
              <th className="px-3 py-2 text-right font-medium">CloudDesk</th>
            </tr>
          </thead>
          <tbody className="divide-y">
            {r.ec2.map((i) => (
              <tr key={i.instance_id}>
                <td className="px-3 py-2">
                  <p className="font-medium">{i.name ?? "(no name)"}</p>
                  <p className="text-muted-foreground font-mono text-[11px]">{i.instance_id}</p>
                </td>
                <td className="px-3 py-2 font-mono text-xs">{i.instance_type}</td>
                <td className="px-3 py-2">
                  <span className={cn("inline-flex items-center gap-1.5 text-xs", i.state === "running" ? "text-ok" : "text-muted-foreground")}>
                    <span className={cn("size-1.5 rounded-full", i.state === "running" ? "bg-ok" : "bg-muted-foreground")} />{i.state}
                  </span>
                </td>
                <td className="px-3 py-2 font-mono text-xs">{i.availability_zone ?? i.region}</td>
                <td className="px-3 py-2 text-right tabular-nums">{i.cpu_utilization_percent == null ? "–" : `${i.cpu_utilization_percent}%`}</td>
                <td className="px-3 py-2 text-right">
                  {i.monitored ? (
                    <Badge variant="outline" className="text-ok border-ok/30">Monitored</Badge>
                  ) : i.state === "running" && canEdit ? (
                    <Button size="sm" variant="outline" onClick={() => monitor(i)} disabled={linking === i.instance_id}>
                      {linking === i.instance_id ? <Loader2 className="animate-spin" /> : <Plus />} Monitor
                    </Button>
                  ) : (
                    <span className="text-muted-foreground text-xs">–</span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {r.rds.length > 0 && (
        <div className="overflow-x-auto rounded-lg border">
          <table className="w-full text-sm">
            <thead className="bg-secondary/40 text-muted-foreground text-left text-xs">
              <tr>
                <th className="px-3 py-2 font-medium">Database</th>
                <th className="px-3 py-2 font-medium">Engine</th>
                <th className="px-3 py-2 font-medium">Class</th>
                <th className="px-3 py-2 font-medium">Status</th>
                <th className="px-3 py-2 font-medium">Region</th>
                <th className="px-3 py-2 text-right font-medium">Storage</th>
              </tr>
            </thead>
            <tbody className="divide-y">
              {r.rds.map((d) => (
                <tr key={`${d.region}/${d.db_instance_id}`}>
                  <td className="px-3 py-2">
                    <p className="font-medium">{d.db_instance_id}</p>
                    {d.endpoint && <p className="text-muted-foreground font-mono text-[11px]">{d.endpoint}</p>}
                  </td>
                  <td className="px-3 py-2 text-xs">{d.engine} {d.engine_version}{d.multi_az ? " · Multi-AZ" : ""}</td>
                  <td className="px-3 py-2 font-mono text-xs">{d.instance_class}</td>
                  <td className={cn("px-3 py-2 text-xs", d.status === "available" ? "text-ok" : "text-muted-foreground")}>{d.status}</td>
                  <td className="px-3 py-2 font-mono text-xs">{d.region}</td>
                  <td className="px-3 py-2 text-right tabular-nums">{d.storage_gb} GB</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

// ---------- Demo mode without a backend (NEXT_PUBLIC_USE_API unset) ----------

function offlineDemo(): Discovery {
  const fleet: [string, string, string, string][] = [
    ["web-prod-1", "t3.micro", "running", "us-east-1a"], ["web-prod-2", "t3.micro", "running", "us-east-1b"],
    ["api-prod-1", "t3.small", "running", "us-east-1a"], ["worker-prod-1", "t3.small", "running", "us-east-1c"],
    ["bastion", "t3.nano", "stopped", "us-east-1a"], ["web-eu-1", "t3.micro", "running", "eu-west-1a"],
    ["staging-all-in-one", "t3.micro", "running", "eu-west-1b"], ["reporting-win", "t3.medium", "stopped", "eu-west-1a"],
  ];
  const ec2: Ec2[] = fleet.map(([name, type, state, az], n) => ({
    instance_id: `i-0demo${(n * 7919).toString(16).padStart(12, "0")}`, name, instance_type: type, state,
    region: az.slice(0, -1), availability_zone: az, private_ip: `10.0.${n}.10`, public_ip: null,
    platform: name.endsWith("win") ? "Windows" : "Linux/UNIX", launch_time: null, tags: { Name: name },
    cpu_utilization_percent: state === "running" ? Math.round((8 + Math.random() * 60) * 10) / 10 : null, monitored: false,
  }));
  const rds: Rds[] = [
    { db_instance_id: "orders-db", engine: "postgres", engine_version: "17.2", instance_class: "db.t4g.micro", status: "available", region: "us-east-1", multi_az: true, storage_gb: 20, endpoint: "orders-db.cdemo.us-east-1.rds.amazonaws.com" },
    { db_instance_id: "analytics-db", engine: "mysql", engine_version: "8.4.3", instance_class: "db.t4g.micro", status: "available", region: "us-east-1", multi_az: false, storage_gb: 50, endpoint: "analytics-db.cdemo.us-east-1.rds.amazonaws.com" },
    { db_instance_id: "staging-db", engine: "postgres", engine_version: "16.6", instance_class: "db.t4g.micro", status: "stopped", region: "eu-west-1", multi_az: false, storage_gb: 20, endpoint: null },
  ];
  return {
    mode: "demo", account_id: "123456789012", account_alias: "clouddesk-demo", synced_at: new Date().toISOString(),
    summary: { ec2_total: ec2.length, ec2_running: ec2.filter((i) => i.state === "running").length, ec2_monitored: 0, rds_total: rds.length, regions: ["eu-west-1", "us-east-1"] },
    ec2, rds, warnings: [],
  };
}
