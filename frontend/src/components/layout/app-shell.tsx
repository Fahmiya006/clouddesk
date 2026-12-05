"use client";

import { useState } from "react";
import Link from "next/link";
import { Bell, Menu, Search } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Sheet, SheetContent, SheetDescription, SheetTitle } from "@/components/ui/sheet";
import { useSession } from "@/hooks/use-session";
import { LiveProvider } from "@/lib/live/live-provider";
import { LiveIndicator } from "./live-indicator";
import { OrgSwitcher } from "./org-switcher";
import { Logo, SidebarNav } from "./sidebar-nav";

// The frame around every logged-in page: sidebar + top bar + content.
// On screens narrower than 1024px the sidebar becomes a slide-out sheet.
export function AppShell({ children }: { children: React.ReactNode }) {
  const [menuOpen, setMenuOpen] = useState(false);
  const session = useSession();

  return (
    <LiveProvider>
    <div className="min-h-screen">
      <aside className="bg-sidebar fixed inset-y-0 left-0 z-30 hidden w-64 border-r lg:block print:hidden">
        <SidebarNav />
      </aside>

      <Sheet open={menuOpen} onOpenChange={setMenuOpen}>
        <SheetContent side="left" className="bg-sidebar w-72 p-0">
          <SheetTitle className="sr-only">Navigation</SheetTitle>
          <SheetDescription className="sr-only">Go to a page</SheetDescription>
          <SidebarNav onNavigate={() => setMenuOpen(false)} />
        </SheetContent>
      </Sheet>

      <div className="lg:pl-64 print:pl-0">
        <header className="bg-background/85 sticky top-0 z-20 flex h-16 print:hidden items-center gap-3 border-b px-4 backdrop-blur sm:px-6">
          <Button variant="ghost" size="icon" className="lg:hidden" onClick={() => setMenuOpen(true)} aria-label="Open menu">
            <Menu className="size-5" />
          </Button>
          <div className="lg:hidden">
            <Logo />
          </div>

          <OrgSwitcher className="hidden sm:flex" />

          <label className="relative hidden max-w-sm flex-1 md:block">
            <span className="sr-only">Search</span>
            <Search className="text-muted-foreground pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2" />
            <Input type="search" placeholder="Search servers, monitors, incidents…" className="bg-card pl-9" />
          </label>

          <div className="ml-auto flex items-center gap-2">
            <LiveIndicator />
            {session?.openIncidents != null && (
              <Link href="/incidents" className="text-muted-foreground hover:text-foreground hidden items-center gap-2 rounded-full border px-3 py-1 text-xs xl:flex">
                <span className={`size-1.5 rounded-full ${session.openIncidents ? "bg-warn" : "bg-ok"}`} />
                {session.openIncidents ? `${session.openIncidents} open incident${session.openIncidents > 1 ? "s" : ""}` : "No open incidents"}
              </Link>
            )}
            <Button variant="ghost" size="icon" className="relative" aria-label="Notifications">
              <Bell className="size-5" />
              {!!session?.openIncidents && <span className="bg-bad absolute top-2 right-2 size-2 rounded-full" />}
            </Button>
          </div>
        </header>

        <div className="border-b px-4 py-2 sm:hidden">
          <OrgSwitcher className="w-full max-w-none" />
        </div>

        <main className="mx-auto max-w-[1400px] px-4 py-6 sm:px-6 lg:py-8">{children}</main>
      </div>
    </div>
    </LiveProvider>
  );
}
