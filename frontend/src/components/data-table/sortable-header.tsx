"use client";

import type { Column } from "@tanstack/react-table";
import { ArrowDown, ArrowUp, ChevronsUpDown } from "lucide-react";
import { cn } from "@/lib/utils";

// A column title you can click to sort (ascending → descending → off).
export function SortableHeader<TData, TValue>({
  column,
  title,
  className,
}: {
  column: Column<TData, TValue>;
  title: string;
  className?: string;
}) {
  const sorted = column.getIsSorted();
  const Icon = sorted === "asc" ? ArrowUp : sorted === "desc" ? ArrowDown : ChevronsUpDown;
  return (
    <button
      type="button"
      onClick={column.getToggleSortingHandler()}
      className={cn("hover:text-foreground -ml-1 inline-flex items-center gap-1 rounded px-1 py-0.5", sorted && "text-foreground", className)}
    >
      {title}
      <Icon className="size-3.5 opacity-70" />
    </button>
  );
}
