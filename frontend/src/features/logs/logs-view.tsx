"use client";

import { useMemo, useState } from "react";
import type { ColumnDef } from "@tanstack/react-table";
import { ChevronRight, Lock } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { Card, CardContent } from "@/components/ui/card";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { cn } from "@/lib/utils";
import type { LogLevel, LogRecord } from "@/types/monitoring";

const levelStyle: Record<LogLevel, string> = {
  debug: "text-muted-foreground border-border",
  info: "text-sky-300 border-sky-400/30",
  warning: "text-warn border-warn/30",
  error: "text-bad border-bad/30",
  critical: "text-white bg-bad/80 border-bad",
};
const levels: LogLevel[] = ["debug", "info", "warning", "error", "critical"];
const levelRank: Record<LogLevel, number> = { debug: 0, info: 1, warning: 2, error: 3, critical: 4 };

const ranges = [
  { value: "15", label: "Last 15 minutes" },
  { value: "60", label: "Last hour" },
  { value: "1440", label: "Last 24 hours" },
  { value: "10080", label: "Last 7 days" },
];

const tsFmt = new Intl.DateTimeFormat("en-GB", { month: "short", day: "2-digit", hour: "2-digit", minute: "2-digit", second: "2-digit" });

const columns: ColumnDef<LogRecord>[] = [
  {
    id: "expand",
    header: () => <span className="sr-only">Expand</span>,
    cell: () => <ChevronRight className="text-muted-foreground size-3.5 transition-transform [tr[aria-expanded=true]_&]:rotate-90" />,
    enableSorting: false,
  },
  {
    accessorKey: "timestamp",
    header: ({ column }) => <SortableHeader column={column} title="Time" />,
    cell: ({ row }) => <span className="font-mono text-xs tabular-nums" suppressHydrationWarning>{tsFmt.format(new Date(row.original.timestamp))}</span>,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "level",
    header: ({ column }) => <SortableHeader column={column} title="Level" />,
    cell: ({ row }) => (
      <span className={cn("inline-block w-[68px] rounded border px-1.5 py-0.5 text-center font-mono text-[10px] font-semibold uppercase", levelStyle[row.original.level])}>
        {row.original.level}
      </span>
    ),
    sortingFn: (a, b) => levelRank[a.original.level] - levelRank[b.original.level],
    filterFn: "equals",
  },
  {
    accessorKey: "service",
    header: "Service",
    cell: ({ row }) => <span className="text-xs">{row.original.service}</span>,
    filterFn: "equals",
  },
  {
    accessorKey: "host",
    header: "Host",
    cell: ({ row }) => <span className="text-muted-foreground font-mono text-xs">{row.original.host}</span>,
  },
  {
    id: "message",
    // search covers the message, request ID and attribute values
    accessorFn: (l) => `${l.message} ${l.request_id ?? ""} ${Object.values(l.attributes).join(" ")}`,
    header: "Message",
    cell: ({ row }) => <span className="block max-w-[560px] truncate font-mono text-xs">{row.original.message}</span>,
  },
];

function LogDetails({ log }: { log: LogRecord }) {
  const record = { ...log, id: undefined };
  return (
    <div className="space-y-2">
      <p className="font-mono text-xs break-all">{log.message}</p>
      <pre className="bg-background overflow-x-auto rounded-md border p-3 font-mono text-[11px] leading-relaxed">
        {JSON.stringify(record, null, 2)}
      </pre>
      <p className="text-muted-foreground flex items-center gap-1.5 text-[11px]">
        <Lock className="size-3" /> Passwords, tokens, keys, emails and card numbers are replaced with [REDACTED].
      </p>
    </div>
  );
}

export function LogsView({ logs }: { logs: LogRecord[] }) {
  const [range, setRange] = useState("1440");

  // The newest log is "now" for the demo, so the time filter stays stable.
  const visible = useMemo(() => {
    const newest = logs.reduce((m, l) => Math.max(m, new Date(l.timestamp).getTime()), 0);
    const cutoff = newest - Number(range) * 60_000;
    return logs.filter((l) => new Date(l.timestamp).getTime() >= cutoff);
  }, [logs, range]);

  const counts = levels.map((lv) => ({ level: lv, count: visible.filter((l) => l.level === lv).length }));
  const services = [...new Set(logs.map((l) => l.service))].sort();

  return (
    <>
      <PageHeader title="Logs" description="Structured logs from CloudDesk services. Click a line to see all its fields." />

      <div className="mb-4 flex flex-wrap gap-2">
        {counts.map((c) => (
          <span key={c.level} className={cn("rounded-md border px-2.5 py-1 font-mono text-xs", levelStyle[c.level])}>
            <span className="uppercase">{c.level}</span> <span className="tabular-nums">{c.count}</span>
          </span>
        ))}
      </div>

      <Card className="pt-4 pb-4">
        <CardContent className="px-0">
          <DataTable
            columns={columns}
            data={visible}
            pageSize={25}
            searchPlaceholder="Search message, request ID…"
            emptyTitle="No logs in this period"
            emptyDescription="Try a longer time range."
            renderExpanded={(l) => <LogDetails log={l} />}
            filters={[
              { columnId: "level", label: "Levels", options: levels.map((l) => ({ value: l, label: l[0].toUpperCase() + l.slice(1) })) },
              { columnId: "service", label: "Services", options: services.map((s) => ({ value: s, label: s })) },
            ]}
            toolbarExtra={
              <Select value={range} onValueChange={setRange}>
                <SelectTrigger size="sm" className="min-w-[150px]" aria-label="Time range"><SelectValue /></SelectTrigger>
                <SelectContent>
                  {ranges.map((r) => <SelectItem key={r.value} value={r.value}>{r.label}</SelectItem>)}
                </SelectContent>
              </Select>
            }
          />
        </CardContent>
      </Card>
    </>
  );
}
