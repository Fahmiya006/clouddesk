"use client";

import { RouteError } from "@/components/common/route-error";

export default function PageError({ reset }: { error: Error; reset: () => void }) {
  return <RouteError reset={reset} />;
}
