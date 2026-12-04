"use client";

import { Fragment, useState } from "react";
import {
  type ColumnDef, type ColumnFiltersState, type SortingState,
  flexRender, getCoreRowModel, getFilteredRowModel, getPaginationRowModel,
  getSortedRowModel, useReactTable,
} from "@tanstack/react-table";
import { Search, SearchX } from "lucide-react";
import { EmptyState } from "@/components/common/empty-state";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { DataTablePagination } from "./data-table-pagination";

export type FacetFilter = {
  columnId: string;
  label: string; // e.g. "Severity"
  options: { label: string; value: string }[];
};

// A reusable table with search, column filters, sorting and pagination.
// Give it rows (`data`), column definitions, and optionally which filters to show.
// Every list page (servers, incidents, alerts, logs…) can reuse it.
export function DataTable<TData, TValue>({
  columns,
  data,
  searchPlaceholder = "Search…",
  filters = [],
  pageSize = 10,
  emptyTitle = "Nothing here yet",
  emptyDescription,
  onRowClick,
  renderExpanded,
  toolbarExtra,
}: {
  columns: ColumnDef<TData, TValue>[];
  data: TData[];
  searchPlaceholder?: string;
  filters?: FacetFilter[];
  pageSize?: number;
  emptyTitle?: string;
  emptyDescription?: string;
  onRowClick?: (row: TData) => void; // makes rows clickable, e.g. to open a details page
  renderExpanded?: (row: TData) => React.ReactNode; // click a row to show more under it
  toolbarExtra?: React.ReactNode; // extra controls next to the filters
}) {
  "use no memo"; // TanStack Table manages its own updates; tell the React Compiler to skip this component
  const [sorting, setSorting] = useState<SortingState>([]);
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([]);
  const [globalFilter, setGlobalFilter] = useState("");
  const [expanded, setExpanded] = useState<string | null>(null);

  const table = useReactTable({
    data,
    columns,
    state: { sorting, columnFilters, globalFilter },
    onSortingChange: setSorting,
    onColumnFiltersChange: setColumnFilters,
    onGlobalFilterChange: setGlobalFilter,
    globalFilterFn: "includesString",
    getCoreRowModel: getCoreRowModel(),
    getFilteredRowModel: getFilteredRowModel(),
    getSortedRowModel: getSortedRowModel(),
    getPaginationRowModel: getPaginationRowModel(),
    initialState: { pagination: { pageSize } },
  });

  const rows = table.getRowModel().rows;
  const isFiltered = globalFilter !== "" || columnFilters.length > 0;

  return (
    <div className="space-y-3">
      {/* Toolbar: search + filters */}
      <div className="flex flex-col gap-2 px-5 sm:flex-row sm:items-center">
        <label className="relative flex-1 sm:max-w-xs">
          <span className="sr-only">Search</span>
          <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" />
          <Input
            value={globalFilter}
            onChange={(e) => setGlobalFilter(e.target.value)}
            placeholder={searchPlaceholder}
            className="h-8 pl-9"
          />
        </label>
        <div className="flex gap-2">
          {filters.map((f) => {
            const column = table.getColumn(f.columnId);
            const value = (column?.getFilterValue() as string) ?? "all";
            return (
              <Select
                key={f.columnId}
                value={value}
                onValueChange={(v) => column?.setFilterValue(v === "all" ? undefined : v)}
              >
                <SelectTrigger size="sm" className="min-w-[130px]" aria-label={f.label}>
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectItem value="all">All {f.label.toLowerCase()}</SelectItem>
                  {f.options.map((o) => (
                    <SelectItem key={o.value} value={o.value}>{o.label}</SelectItem>
                  ))}
                </SelectContent>
              </Select>
            );
          })}
          {toolbarExtra}
        </div>
      </div>

      <Table>
        <TableHeader>
          {table.getHeaderGroups().map((hg) => (
            <TableRow key={hg.id} className="hover:bg-transparent border-t">
              {hg.headers.map((header) => (
                <TableHead key={header.id} className="first:pl-5 last:pr-5">
                  {header.isPlaceholder ? null : flexRender(header.column.columnDef.header, header.getContext())}
                </TableHead>
              ))}
            </TableRow>
          ))}
        </TableHeader>
        <TableBody>
          {rows.length ? (
            rows.map((row) => {
              const isOpen = expanded === row.id;
              const handleClick = onRowClick
                ? () => onRowClick(row.original)
                : renderExpanded
                  ? () => setExpanded(isOpen ? null : row.id)
                  : undefined;
              return (
                <Fragment key={row.id}>
                  <TableRow
                    onClick={handleClick}
                    aria-expanded={renderExpanded ? isOpen : undefined}
                    data-state={isOpen ? "selected" : undefined}
                    className={handleClick ? "cursor-pointer" : undefined}
                  >
                    {row.getVisibleCells().map((cell) => (
                      <TableCell key={cell.id} className="first:pl-5 last:pr-5">
                        {flexRender(cell.column.columnDef.cell, cell.getContext())}
                      </TableCell>
                    ))}
                  </TableRow>
                  {isOpen && renderExpanded && (
                    <TableRow className="bg-muted/40 hover:bg-muted/40">
                      <TableCell colSpan={columns.length} className="px-5 py-3 whitespace-normal">
                        {renderExpanded(row.original)}
                      </TableCell>
                    </TableRow>
                  )}
                </Fragment>
              );
            })
          ) : (
            <TableRow className="hover:bg-transparent">
              <TableCell colSpan={columns.length} className="p-0">
                {isFiltered ? (
                  <EmptyState icon={SearchX} title="No matching results" description="Try a different search or clear the filters." />
                ) : (
                  <EmptyState title={emptyTitle} description={emptyDescription} />
                )}
              </TableCell>
            </TableRow>
          )}
        </TableBody>
      </Table>

      {table.getPageCount() > 1 && <DataTablePagination table={table} />}
    </div>
  );
}
