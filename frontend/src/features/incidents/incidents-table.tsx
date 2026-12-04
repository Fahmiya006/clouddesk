"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { formatDuration, timeAgo } from "@/lib/format";
import type { IncidentRecord } from "@/types/monitoring";
import { AlertSeverityBadge, IncidentStateBadge } from "../alerts/badges";

const statusRank = { open: 2, acknowledged: 1, resolved: 0 };
const sevRank = { critical: 2, warning: 1, info: 0 };

export const minutesBetween = (a: string, b: string) => Math.round((new Date(b).getTime() - new Date(a).getTime()) / 60000);

const columns: ColumnDef<IncidentRecord>[] = [
  {
    id: "title",
    accessorFn: (i) => `#${i.number} ${i.title} ${i.target_name}`,
    header: ({ column }) => <SortableHeader column={column} title="Incident" />,
    cell: ({ row }) => (
      <div className="min-w-[220px]">
        <Link href={`/incidents/${row.original.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
          {row.original.title}
        </Link>
        <p className="text-muted-foreground mt-0.5 text-xs">
          <span className="font-mono">#{row.original.number}</span> · {row.original.target_name}
        </p>
      </div>
    ),
  },
  {
    accessorKey: "status",
    header: ({ column }) => <SortableHeader column={column} title="Status" />,
    cell: ({ row }) => <IncidentStateBadge status={row.original.status} />,
    sortingFn: (a, b) => statusRank[a.original.status] - statusRank[b.original.status],
    filterFn: "equals",
  },
  {
    accessorKey: "severity",
    header: ({ column }) => <SortableHeader column={column} title="Severity" />,
    cell: ({ row }) => <AlertSeverityBadge severity={row.original.severity} />,
    sortingFn: (a, b) => sevRank[a.original.severity] - sevRank[b.original.severity],
    filterFn: "equals",
  },
  {
    accessorKey: "created_at",
    header: ({ column }) => <SortableHeader column={column} title="Opened" />,
    cell: ({ row }) => <span className="text-muted-foreground text-xs" suppressHydrationWarning>{timeAgo(row.original.created_at)}</span>,
    enableGlobalFilter: false,
  },
  {
    id: "duration",
    header: "Time to resolve",
    cell: ({ row }) => {
      const i = row.original;
      return i.resolved_at ? (
        <span className="text-xs tabular-nums">{formatDuration(minutesBetween(i.created_at, i.resolved_at))}</span>
      ) : (
        <span className="text-muted-foreground text-xs">–</span>
      );
    },
  },
];

// Searchable, filterable incidents table. Used on the Incidents page and the dashboard.
export function IncidentsTable({ incidents, pageSize = 10 }: { incidents: IncidentRecord[]; pageSize?: number }) {
  const router = useRouter();
  return (
    <DataTable
      columns={columns}
      data={incidents}
      pageSize={pageSize}
      searchPlaceholder="Search incidents…"
      emptyTitle="No incidents"
      emptyDescription="All quiet. Incidents open automatically when a critical alert fires."
      onRowClick={(i) => router.push(`/incidents/${i.id}`)}
      filters={[
        { columnId: "status", label: "Statuses", options: [{ value: "open", label: "Open" }, { value: "acknowledged", label: "Acknowledged" }, { value: "resolved", label: "Resolved" }] },
        { columnId: "severity", label: "Severities", options: [{ value: "critical", label: "Critical" }, { value: "warning", label: "Warning" }, { value: "info", label: "Info" }] },
      ]}
    />
  );
}
