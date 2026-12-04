"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import type { ColumnDef } from "@tanstack/react-table";
import { DataTable } from "@/components/data-table/data-table";
import { SortableHeader } from "@/components/data-table/sortable-header";
import { HealthBadge } from "@/components/common/status-badges";
import { UsageBar } from "@/components/common/usage-bar";
import { formatUptime, timeAgo } from "@/lib/format";
import { serverHealth } from "@/lib/health";
import type { Server } from "@/types/monitoring";

// The table works on rows with health already worked out,
// so it can be sorted and filtered like any other column.
type Row = Server & { health: ReturnType<typeof serverHealth> };

const healthRank = { critical: 3, warning: 2, healthy: 1, offline: 0 };

const columns: ColumnDef<Row>[] = [
  {
    id: "name",
    // search matches name, IP, OS and tags
    accessorFn: (s) => `${s.name} ${s.ip} ${s.os ?? ""} ${s.tags.join(" ")}`,
    header: ({ column }) => <SortableHeader column={column} title="Server" />,
    cell: ({ row }) => {
      const s = row.original;
      return (
        <div className="min-w-[180px]">
          <Link href={`/servers/${s.id}`} className="font-medium hover:underline" onClick={(e) => e.stopPropagation()}>
            {s.name}
          </Link>
          <p className="text-muted-foreground mt-0.5 font-mono text-xs">{s.ip}</p>
        </div>
      );
    },
  },
  {
    accessorKey: "health",
    header: ({ column }) => <SortableHeader column={column} title="Health" />,
    cell: ({ row }) => <HealthBadge health={row.original.health} />,
    sortingFn: (a, b) => healthRank[a.original.health] - healthRank[b.original.health],
    filterFn: "equals",
  },
  {
    accessorKey: "region",
    header: ({ column }) => <SortableHeader column={column} title="Region" />,
    cell: ({ row }) => <span className="text-muted-foreground text-xs">{row.original.region}</span>,
    filterFn: "equals",
  },
  {
    id: "cpu",
    accessorFn: (s) => s.latest?.cpu_percent ?? 0,
    header: ({ column }) => <SortableHeader column={column} title="CPU" />,
    cell: ({ getValue }) => <UsageBar value={getValue<number>()} />,
    enableGlobalFilter: false,
  },
  {
    id: "memory",
    accessorFn: (s) => s.latest?.memory_percent ?? 0,
    header: ({ column }) => <SortableHeader column={column} title="Memory" />,
    cell: ({ getValue }) => <UsageBar value={getValue<number>()} />,
    enableGlobalFilter: false,
  },
  {
    id: "disk",
    accessorFn: (s) => s.latest?.disk_percent ?? 0,
    header: ({ column }) => <SortableHeader column={column} title="Disk" />,
    cell: ({ getValue }) => <UsageBar value={getValue<number>()} />,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "uptime_seconds",
    header: ({ column }) => <SortableHeader column={column} title="Uptime" />,
    cell: ({ row }) => <span className="text-xs tabular-nums">{row.original.uptime_seconds != null ? formatUptime(row.original.uptime_seconds) : "–"}</span>,
    enableGlobalFilter: false,
  },
  {
    accessorKey: "last_seen_at",
    header: "Last seen",
    cell: ({ row }) => (
      <span className="text-muted-foreground text-xs" suppressHydrationWarning>
        {row.original.last_seen_at ? timeAgo(row.original.last_seen_at) : "never"}
      </span>
    ),
    enableGlobalFilter: false,
  },
];

const cap = (v: string) => v[0].toUpperCase() + v.slice(1);

export function ServersTable({ servers }: { servers: Server[] }) {
  const router = useRouter();
  const rows: Row[] = servers.map((s) => ({ ...s, health: serverHealth(s) }));
  const regions = [...new Set(servers.map((s) => s.region).filter((r): r is string => !!r))].sort();

  return (
    <DataTable
      columns={columns}
      data={rows}
      pageSize={10}
      searchPlaceholder="Search name, IP, OS or tag…"
      emptyTitle="No servers yet"
      emptyDescription="Add a server and install the agent to start collecting metrics."
      onRowClick={(s) => router.push(`/servers/${s.id}`)}
      filters={[
        { columnId: "health", label: "Health", options: ["healthy", "warning", "critical", "offline"].map((v) => ({ value: v, label: cap(v) })) },
        { columnId: "region", label: "Regions", options: regions.map((r) => ({ value: r, label: r })) },
      ]}
    />
  );
}
