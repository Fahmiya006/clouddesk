import { Skeleton } from "@/components/ui/skeleton";

export default function Loading() {
  return (
    <div aria-busy="true" aria-label="Loading">
      <Skeleton className="h-4 w-20" />
      <Skeleton className="mt-5 h-7 w-48" />
      <Skeleton className="mt-2 h-4 w-80" />
      <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[136px] rounded-xl" />)}
      </div>
      <div className="mt-8 grid gap-4 xl:grid-cols-3">
        <div className="grid gap-4 md:grid-cols-2 xl:col-span-2">
          {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[280px] rounded-xl" />)}
        </div>
        <Skeleton className="h-[580px] rounded-xl" />
      </div>
    </div>
  );
}
