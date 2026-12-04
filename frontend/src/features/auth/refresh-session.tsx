"use client";

import { useEffect } from "react";
import { Loader2 } from "lucide-react";
import { API_PREFIX } from "@/lib/config";
import { safeNext } from "@/lib/safe-next";

// Swaps the refresh cookie for a new access cookie, then goes back to the page.
// If that fails (logged out or expired), goes to the login page.
export function RefreshSession() {
  useEffect(() => {
    const next = safeNext(new URLSearchParams(window.location.search).get("next"));
    fetch(`${API_PREFIX}/auth/refresh`, { method: "POST", credentials: "include" })
      .then((r) => {
        window.location.replace(r.ok ? next : `/login?next=${encodeURIComponent(next)}`);
      })
      .catch(() => window.location.replace(`/login?next=${encodeURIComponent(next)}`));
  }, []);

  return (
    <div className="text-muted-foreground flex items-center justify-center gap-2 py-10 text-sm" role="status">
      <Loader2 className="size-4 animate-spin" /> Checking your session…
    </div>
  );
}
