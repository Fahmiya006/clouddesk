"use client";

import type { ColumnDef } from "@tanstack/react-table";
import { CheckCircle2, XCircle } from "lucide-react";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import type { CheckResult } from "@/types/monitoring";

const timeFmt = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit" });

const columns: ColumnDef<CheckResult>[] = [
  {
    id: "result",
    accessorFn: (c) => (c.is_up ? "ok" : "failed"),
    header: "Result",
    cell: ({ row }) =>
      row.original.is_up ? (
        <span className="text-ok inline-flex items-center gap-1.5 text-xs font-medium"><CheckCircle2 className="size-3.5" /> OK</span>
      ) : (
        <span className="text-bad inline-flex items-center gap-1.5 text-xs font-medium"><XCircle className="size-3.5" /> Failed</span>
      ),
    filterFn: "equals",
  },
  {
    accessorKey: "checked_at",
    header: ({ column }) => <SortableHeader column={column} title="Time" />,
    cell: ({ row }) => <span className="text-xs tabular-nums" suppressHydrationWarning>{timeFmt.format(new Date(row.original.checked_at))}</span>,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "status_code",
    header: "Status",
    cell: ({ row }) => <span className="font-mono text-xs">{row.original.status_code ?? "–"}</span>,
  },
  {
    accessorKey: "response_time_ms",
    header: ({ column }) => <SortableHeader column={column} title="Response" />,
    cell: ({ row }) => <span className="text-xs tabular-nums">{row.original.response_time_ms === null ? "–" : `${row.original.response_time_ms} ms`}</span>,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "error",
    header: "Error",
    cell: ({ row }) => <span className="text-muted-foreground text-xs">{row.original.error ?? ""}</span>,
  },
];

export function ChecksTable({ checks }: { checks: CheckResult[] }) {
  return (
    <DataTable
      columns={columns}
      data={checks}
      pageSize={10}
      searchPlaceholder="Search status code or error…"
      emptyTitle="No checks yet"
      emptyDescription="The first check runs within a minute of adding the application."
      filters={[{ columnId: "result", label: "Results", options: [{ value: "ok", label: "OK" }, { value: "failed", label: "Failed" }] }]}
    />
  );
}
