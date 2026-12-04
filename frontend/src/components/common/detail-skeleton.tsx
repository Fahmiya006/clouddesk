import { Skeleton } from "@/components/ui/skeleton";

// Generic placeholder for detail pages (back link, title, 4 tiles, content).
export function DetailSkeleton() {
  return (
    <div aria-busy="true" aria-label="Loading">
      <Skeleton className="h-4 w-24" />
      <Skeleton className="mt-5 h-7 w-56" />
      <Skeleton className="mt-2 h-4 w-80" />
      <div className="mt-6 grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        {Array.from({ length: 4 }).map((_, i) => <Skeleton key={i} className="h-[110px] rounded-xl" />)}
      </div>
      <Skeleton className="mt-4 h-[130px] rounded-xl" />
      <div className="mt-4 grid gap-4 xl:grid-cols-3">
        <Skeleton className="h-[330px] rounded-xl xl:col-span-2" />
        <Skeleton className="h-[330px] rounded-xl" />
      </div>
    </div>
  );
}
