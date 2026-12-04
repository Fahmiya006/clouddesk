"use client";

import { ErrorState } from "@/components/common/error-state";

// Use from any route's error.tsx: export { RouteError as default } …
export function RouteError({ reset, what = "this page" }: { reset: () => void; what?: string }) {
  return (
    <ErrorState
      title={`Couldn't load ${what}`}
      description="The data didn't arrive. This is usually temporary."
      onRetry={reset}
    />
  );
}
