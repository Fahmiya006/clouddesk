import { Skeleton } from "@/components/ui/skeleton";

// Placeholder for a page that is mostly a table.
export function TableSkeleton({ rows = 8, withCards = 0 }: { rows?: number; withCards?: number }) {
  return (
    <div aria-busy="true" aria-label="Loading">
      <Skeleton className="h-7 w-40" />
      <Skeleton className="mt-2 h-4 w-72" />
      {withCards > 0 && (
        <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
          {Array.from({ length: withCards }).map((_, i) => (
            <Skeleton key={i} className="h-[104px] rounded-xl" />
          ))}
        </div>
      )}
      <div className="bg-card mt-6 space-y-3 rounded-xl border p-5">
        <Skeleton className="h-8 w-64" />
        {Array.from({ length: rows }).map((_, i) => (
          <Skeleton key={i} className="h-10 w-full" />
        ))}
      </div>
    </div>
  );
}
