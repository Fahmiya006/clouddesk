"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { Activity, ArrowDownCircle, ArrowUpCircle, Timer } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { Card, CardContent } from "@/components/ui/card";
import { timeAgo } from "@/lib/format";
import { createMonitor } from "@/services/actions";
import type { Monitor, MonitorCreate } from "@/types/monitoring";
import { AddApplicationSheet } from "./add-application-sheet";
import { MonitorStatusBadge, formatPct, uptimeTone } from "./monitor-status";

const statusRank = { down: 3, pending: 2, up: 1, paused: 0 };
const intervalText = (s: number) => (s < 3600 ? `${s / 60} min` : `${s / 3600} h`);

const columns: ColumnDef<Monitor>[] = [
  {
    id: "name",
    accessorFn: (m) => `${m.name} ${m.url}`,
    header: ({ column }) => <SortableHeader column={column} title="Application" />,
    cell: ({ row }) => (
      <div className="max-w-[320px] min-w-[200px]">
        <Link href={`/applications/${row.original.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
          {row.original.name}
        </Link>
        <p className="text-muted-foreground mt-0.5 truncate font-mono text-xs">{row.original.url}</p>
      </div>
    ),
  },
  {
    accessorKey: "current_status",
    header: ({ column }) => <SortableHeader column={column} title="Status" />,
    cell: ({ row }) => <MonitorStatusBadge status={row.original.current_status} />,
    sortingFn: (a, b) => statusRank[a.original.current_status] - statusRank[b.original.current_status],
    filterFn: "equals",
  },
  {
    id: "uptime24",
    accessorFn: (m) => m.uptime["24h"],
    header: ({ column }) => <SortableHeader column={column} title="Uptime 24h" />,
    cell: ({ getValue }) => <span className={`tabular-nums ${uptimeTone(getValue<number>())}`}>{formatPct(getValue<number>())}</span>,
    enableGlobalFilter: false,
  },
  {
    id: "uptime30",
    accessorFn: (m) => m.uptime["30d"],
    header: ({ column }) => <SortableHeader column={column} title="Uptime 30d" />,
    cell: ({ getValue }) => <span className={`tabular-nums ${uptimeTone(getValue<number>())}`}>{formatPct(getValue<number>())}</span>,
    enableGlobalFilter: false,
  },
  {
    id: "response",
    accessorFn: (m) => m.last_response_ms ?? -1,
    header: ({ column }) => <SortableHeader column={column} title="Response" />,
    cell: ({ row }) => {
      const ms = row.original.last_response_ms;
      return ms === null ? <span className="text-muted-foreground">–</span> : <span className={`tabular-nums ${ms > 800 ? "text-warn" : ""}`}>{ms} ms</span>;
    },
    enableGlobalFilter: false,
  },
  {
    accessorKey: "interval_seconds",
    header: ({ column }) => <SortableHeader column={column} title="Interval" />,
    cell: ({ row }) => <span className="text-muted-foreground text-xs">{intervalText(row.original.interval_seconds)}</span>,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "last_checked_at",
    header: "Last check",
    cell: ({ row }) => (
      <span className="text-muted-foreground text-xs" suppressHydrationWarning>
        {row.original.last_checked_at ? timeAgo(row.original.last_checked_at) : "not yet"}
      </span>
    ),
    enableGlobalFilter: false,
  },
];

export function ApplicationsView({ initial }: { initial: Monitor[] }) {
  const router = useRouter();
  const [monitors, setMonitors] = useState(initial);

  async function handleCreate(input: MonitorCreate) {
    const created = await createMonitor(input); // throws on error; the form shows it
    setMonitors((list) => [created, ...list]);
  }

  const up = monitors.filter((m) => m.current_status === "up").length;
  const down = monitors.filter((m) => m.current_status === "down").length;
  const times = monitors.map((m) => m.last_response_ms).filter((v): v is number => v !== null);
  const avg = times.length ? Math.round(times.reduce((a, b) => a + b, 0) / times.length) : 0;

  return (
    <>
      <PageHeader
        title="Applications"
        description="Websites and APIs checked over HTTP on a schedule. Click one for its history."
        actions={<AddApplicationSheet onCreate={handleCreate} />}
      />
      <div className="mb-4 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Monitored" value={monitors.length} icon={Activity} tone="brand" />
        <StatCard label="Up" value={up} icon={ArrowUpCircle} tone="ok" />
        <StatCard label="Down" value={down} icon={ArrowDownCircle} tone="bad" />
        <StatCard label="Avg response" value={`${avg} ms`} icon={Timer} />
      </div>
      <Card className="pt-4 pb-4">
        <CardContent className="px-0">
          <DataTable
            columns={columns}
            data={monitors}
            searchPlaceholder="Search name or URL…"
            emptyTitle="No applications yet"
            emptyDescription="Add a website or API URL to start checking it."
            onRowClick={(m) => router.push(`/applications/${m.id}`)}
            filters={[
              {
                columnId: "current_status",
                label: "Statuses",
                options: [
                  { value: "up", label: "Up" },
                  { value: "down", label: "Down" },
                  { value: "pending", label: "Pending" },
                  { value: "paused", label: "Paused" },
                ],
              },
            ]}
          />
        </CardContent>
      </Card>
    </>
  );
}
