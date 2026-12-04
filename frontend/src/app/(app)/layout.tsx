import { AppShell } from "@/components/layout/app-shell";

// Every page inside the (app) folder gets the sidebar and top bar.
// The (app) name in brackets does not appear in the URL.
export default function AppLayout({ children }: { children: React.ReactNode }) {
  return <AppShell>{children}</AppShell>;
}
