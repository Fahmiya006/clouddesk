"use client";

import { ErrorState } from "@/components/common/error-state";

// Next.js shows this if loading the dashboard throws an error.
export default function DashboardError({ reset }: { error: Error; reset: () => void }) {
  return (
    <ErrorState
      title="Couldn't load the dashboard"
      description="The monitoring data didn't arrive. This is usually temporary."
      onRetry={reset}
    />
  );
}
