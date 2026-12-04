import { AlertOctagon, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/button";

// Shown when data failed to load. `onRetry` tries again.
export function ErrorState({
  title = "Something went wrong",
  description = "We couldn't load this data. Check your connection and try again.",
  onRetry,
}: {
  title?: string;
  description?: string;
  onRetry?: () => void;
}) {
  return (
    <div className="bg-card flex flex-col items-center justify-center rounded-xl border px-6 py-16 text-center">
      <span className="bg-bad/12 text-bad grid size-11 place-items-center rounded-full">
        <AlertOctagon className="size-5" />
      </span>
      <p className="mt-4 font-medium">{title}</p>
      <p className="text-muted-foreground mt-1 max-w-md text-sm">{description}</p>
      {onRetry && (
        <Button variant="outline" size="sm" className="mt-5" onClick={onRetry}>
          <RotateCcw /> Try again
        </Button>
      )}
    </div>
  );
}
