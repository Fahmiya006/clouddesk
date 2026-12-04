"use client";

import { useState } from "react";
import Link from "next/link";
import { muteRule, setRuleEnabled } from "@/services/actions";
import type { ColumnDef } from "@tanstack/react-table";
import { BellOff, BellRing, Clock, ListChecks } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { formatDuration, timeAgo } from "@/lib/format";
import type { AlertEvent, AlertRule } from "@/types/monitoring";
import { AlertSeverityBadge, RuleStateBadge, ruleCondition } from "./badges";
import { NewRuleSheet, type Target } from "./new-rule-sheet";

const sevRank = { critical: 2, warning: 1, info: 0 };
const sevOptions = [
  { value: "critical", label: "Critical" },
  { value: "warning", label: "Warning" },
  { value: "info", label: "Info" },
];

const alertColumns: ColumnDef<AlertEvent>[] = [
  {
    id: "message",
    accessorFn: (a) => `${a.message} ${a.rule_name} ${a.target_name}`,
    header: "Alert",
    cell: ({ row }) => (
      <div className="min-w-[240px]">
        <p className="text-sm">{row.original.message}</p>
        <p className="text-muted-foreground mt-0.5 text-xs">Rule: {row.original.rule_name}</p>
      </div>
    ),
  },
  {
    accessorKey: "severity",
    header: ({ column }) => <SortableHeader column={column} title="Severity" />,
    cell: ({ row }) => <AlertSeverityBadge severity={row.original.severity} />,
    sortingFn: (a, b) => sevRank[a.original.severity] - sevRank[b.original.severity],
    filterFn: "equals",
  },
  {
    accessorKey: "status",
    header: "Status",
    cell: ({ row }) =>
      row.original.status === "firing" ? <RuleStateBadge state="firing" /> : <span className="text-muted-foreground text-xs">Resolved</span>,
    filterFn: "equals",
  },
  {
    accessorKey: "started_at",
    header: ({ column }) => <SortableHeader column={column} title="Started" />,
    cell: ({ row }) => <span className="text-muted-foreground text-xs" suppressHydrationWarning>{timeAgo(row.original.started_at)}</span>,
    enableGlobalFilter: false,
  },
  {
    id: "duration",
    header: "Lasted",
    cell: ({ row }) => {
      const a = row.original;
      if (!a.resolved_at) return <span className="text-bad text-xs">ongoing</span>;
      const mins = Math.round((new Date(a.resolved_at).getTime() - new Date(a.started_at).getTime()) / 60000);
      return <span className="text-xs tabular-nums">{formatDuration(mins)}</span>;
    },
  },
  {
    id: "incident",
    header: "Incident",
    cell: ({ row }) =>
      row.original.incident_id ? (
        <Link href={`/incidents/${row.original.incident_id}`} className="text-primary text-xs hover:underline">
          #{row.original.incident_id.replace("inc-", "")}
        </Link>
      ) : (
        <span className="text-muted-foreground text-xs">–</span>
      ),
  },
];

export function AlertsView({ rules: initialRules, alerts, servers, monitors }: { rules: AlertRule[]; alerts: AlertEvent[]; servers: Target[]; monitors: Target[] }) {
  const [rules, setRules] = useState(initialRules);
  const [error, setError] = useState<string | null>(null);
  const update = (id: string, patch: Partial<AlertRule>) => setRules((rs) => rs.map((r) => (r.id === id ? { ...r, ...patch } : r)));
  // Runs the API call, then updates the row; shows the error above the table if it fails.
  const act = async (fn: () => Promise<Partial<AlertRule> | void>, id: string, fallback: Partial<AlertRule>) => {
    setError(null);
    try {
      update(id, (await fn()) ?? fallback);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Something went wrong.");
    }
  };

  const ruleColumns: ColumnDef<AlertRule>[] = [
    {
      id: "name",
      accessorFn: (r) => `${r.name} ${r.target_name}`,
      header: ({ column }) => <SortableHeader column={column} title="Rule" />,
      cell: ({ row }) => (
        <div className="min-w-[200px]">
          <p className="font-medium">{row.original.name}</p>
          <p className="text-muted-foreground mt-0.5 text-xs">
            {row.original.target_name} · {ruleCondition(row.original)}
          </p>
        </div>
      ),
    },
    {
      accessorKey: "severity",
      header: "Severity",
      cell: ({ row }) => <AlertSeverityBadge severity={row.original.severity} />,
      filterFn: "equals",
    },
    {
      accessorKey: "state",
      header: "State",
      cell: ({ row }) => {
        const r = row.original;
        if (!r.is_enabled) return <span className="text-muted-foreground text-xs">Disabled</span>;
        if (r.muted_until) return <span className="text-muted-foreground inline-flex items-center gap-1 text-xs"><BellOff className="size-3" /> Muted</span>;
        return <RuleStateBadge state={r.state} />;
      },
    },
    {
      id: "actions",
      header: () => <span className="sr-only">Actions</span>,
      cell: ({ row }) => {
        const r = row.original;
        return (
          <div className="flex justify-end gap-1.5">
            <Button
              variant="ghost"
              size="sm"
              disabled={!r.is_enabled}
              onClick={() => act(() => muteRule(r.id, r.muted_until ? null : new Date(Date.now() + 3_600_000).toISOString()), r.id, {})}
            >
              {r.muted_until ? "Unmute" : "Mute 1h"}
            </Button>
            <Button variant="outline" size="sm" onClick={() => act(() => setRuleEnabled(r.id, !r.is_enabled), r.id, { is_enabled: !r.is_enabled })}>
              {r.is_enabled ? "Disable" : "Enable"}
            </Button>
          </div>
        );
      },
    },
  ];

  const firing = alerts.filter((a) => a.status === "firing").length;
  const pending = rules.filter((r) => r.is_enabled && r.state === "pending").length;

  return (
    <>
      <PageHeader
        title="Alerts"
        description="Rules watch your servers and applications. When one fires, critical alerts open an incident."
        actions={<NewRuleSheet servers={servers} monitors={monitors} onCreate={(r) => setRules((rs) => [r, ...rs])} />}
      />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Firing now" value={firing} icon={BellRing} tone={firing ? "bad" : "neutral"} />
        <StatCard label="Pending" value={pending} icon={Clock} tone="warn" />
        <StatCard label="Active rules" value={rules.filter((r) => r.is_enabled).length} icon={ListChecks} tone="brand" />
        <StatCard label="Muted" value={rules.filter((r) => r.muted_until).length} icon={BellOff} />
      </div>

      <Card className="mt-4 pb-4">
        <CardHeader>
          <CardTitle>Alert history</CardTitle>
          <CardDescription>Newest first. Firing alerts stay here until the problem clears.</CardDescription>
        </CardHeader>
        <CardContent className="px-0">
          <DataTable
            columns={alertColumns}
            data={alerts}
            pageSize={8}
            searchPlaceholder="Search alerts…"
            emptyTitle="No alerts yet"
            emptyDescription="When a rule fires, it shows up here."
            filters={[
              { columnId: "status", label: "Statuses", options: [{ value: "firing", label: "Firing" }, { value: "resolved", label: "Resolved" }] },
              { columnId: "severity", label: "Severities", options: sevOptions },
            ]}
          />
        </CardContent>
      </Card>

      <Card className="mt-4 pb-4">
        <CardHeader>
          <CardTitle>Rules</CardTitle>
          <CardDescription>Every new server and application gets an &quot;offline / down&quot; rule automatically.</CardDescription>
          {error && <p className="text-bad text-sm" role="alert">{error}</p>}
        </CardHeader>
        <CardContent className="px-0">
          <DataTable
            columns={ruleColumns}
            data={rules}
            pageSize={10}
            searchPlaceholder="Search rules…"
            emptyTitle="No rules yet"
            filters={[{ columnId: "severity", label: "Severities", options: sevOptions }]}
          />
        </CardContent>
      </Card>
    </>
  );
}
