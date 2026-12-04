import { Logo } from "@/components/layout/sidebar-nav";

// Simple centred layout for login and registration (no sidebar).
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center px-4 py-10">
      {/* soft glow behind the card */}
      <div className="bg-primary/10 pointer-events-none absolute top-0 left-1/2 h-72 w-[36rem] -translate-x-1/2 rounded-full blur-3xl" aria-hidden />
      <div className="relative mb-8">
        <Logo />
      </div>
      <div className="relative w-full max-w-sm">{children}</div>
      <p className="text-muted-foreground relative mt-8 text-xs">Monitoring for small teams</p>
    </div>
  );
}
