"use client";

import { RouteError } from "@/components/common/route-error";

export default function ServerError({ reset }: { error: Error; reset: () => void }) {
  return <RouteError reset={reset} what="this server" />;
}
