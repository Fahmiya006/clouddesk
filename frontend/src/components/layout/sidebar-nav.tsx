"use client";

import { Suspense } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { Cloud, LogOut } from "lucide-react";
import { cn } from "@/lib/utils";
import { useSession } from "@/hooks/use-session";
import { logout } from "@/services/auth";
import { navSections } from "./nav";

export function Logo() {
  return (
    <span className="flex items-center gap-2.5">
      <span className="bg-primary/15 text-primary grid size-8 place-items-center rounded-lg">
        <Cloud className="size-4" strokeWidth={2.25} />
      </span>
      <span className="text-[15px] font-semibold tracking-tight">CloudDesk</span>
    </span>
  );
}

const initials = (name: string) =>
  name.split(/\s+/).filter(Boolean).slice(0, 2).map((p) => p[0]!.toUpperCase()).join("") || "?";

export function SidebarNav({ onNavigate }: { onNavigate?: () => void }) {
  const session = useSession();
  return (
    <div className="flex h-full flex-col">
      <div className="flex h-16 shrink-0 items-center px-5">
        <Logo />
      </div>

      {/* The current URL is only known at request time on dynamic pages, so the
          links render once without a highlight, then with it. */}
      <Suspense fallback={<NavLinks pathname="" onNavigate={onNavigate} />}>
        <CurrentNavLinks onNavigate={onNavigate} />
      </Suspense>

      <div className="border-t p-4">
        <div className="flex items-center gap-3">
          <span className="bg-secondary grid size-8 shrink-0 place-items-center rounded-full text-xs font-medium">
            {initials(session?.name ?? "")}
          </span>
          <div className="min-w-0 text-sm">
            <p className="truncate font-medium">{session?.name ?? "…"}</p>
            <p className="text-muted-foreground truncate text-xs">{session ? `${session.orgName} · ${session.role}` : ""}</p>
          </div>
          <button type="button" onClick={() => logout()} className="text-muted-foreground hover:text-foreground ml-auto rounded-md p-1.5" aria-label="Sign out" title="Sign out">
            <LogOut className="size-4" />
          </button>
        </div>
      </div>
    </div>
  );
}

function CurrentNavLinks({ onNavigate }: { onNavigate?: () => void }) {
  return <NavLinks pathname={usePathname()} onNavigate={onNavigate} />;
}

function NavLinks({ pathname, onNavigate }: { pathname: string; onNavigate?: () => void }) {
  return (
      <nav className="flex-1 space-y-6 overflow-y-auto px-3 py-4" aria-label="Main">
        {navSections.map((section) => (
          <div key={section.title}>
            <p className="text-muted-foreground/70 px-3 pb-2 text-[11px] font-medium tracking-wider uppercase">
              {section.title}
            </p>
            <ul className="space-y-0.5">
              {section.items.map(({ label, href, icon: Icon, ready }) => {
                const active = pathname.startsWith(href);
                const classes = cn(
                  "flex items-center gap-3 rounded-md px-3 py-2 text-sm transition-colors",
                  active ? "bg-secondary text-foreground" : "text-muted-foreground",
                  ready && !active && "hover:bg-secondary/60 hover:text-foreground",
                  !ready && "cursor-not-allowed opacity-55",
                );
                const inner = (
                  <>
                    <Icon className={cn("size-4", active && "text-primary")} />
                    <span className="flex-1">{label}</span>
                    {!ready && <span className="rounded border px-1.5 text-[10px]">Soon</span>}
                  </>
                );
                return (
                  <li key={href}>
                    {ready ? (
                      <Link href={href} prefetch={false} onClick={onNavigate} aria-current={active ? "page" : undefined} className={classes}>
                        {inner}
                      </Link>
                    ) : (
                      <span aria-disabled className={classes}>{inner}</span>
                    )}
                  </li>
                );
              })}
            </ul>
          </div>
        ))}
      </nav>
  );
}
