"use client";

import type { Table } from "@tanstack/react-table";
import { ChevronLeft, ChevronRight } from "lucide-react";
import { Button } from "@/components/ui/button";

export function DataTablePagination<TData>({ table }: { table: Table<TData> }) {
  const { pageIndex, pageSize } = table.getState().pagination;
  const total = table.getFilteredRowModel().rows.length;
  const from = pageIndex * pageSize + 1;
  const to = Math.min(total, from + pageSize - 1);

  return (
    <div className="flex items-center justify-between px-5 pb-1">
      <p className="text-muted-foreground text-xs tabular-nums">
        {from}–{to} of {total}
      </p>
      <div className="flex items-center gap-2">
        <span className="text-muted-foreground mr-1 hidden text-xs sm:inline">
          Page {pageIndex + 1} of {table.getPageCount()}
        </span>
        <Button variant="outline" size="icon-sm" onClick={() => table.previousPage()} disabled={!table.getCanPreviousPage()} aria-label="Previous page">
          <ChevronLeft />
        </Button>
        <Button variant="outline" size="icon-sm" onClick={() => table.nextPage()} disabled={!table.getCanNextPage()} aria-label="Next page">
          <ChevronRight />
        </Button>
      </div>
    </div>
  );
}
