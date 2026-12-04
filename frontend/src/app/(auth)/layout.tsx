import Link from "next/link";
import { Logo } from "@/components/brand/logo";

// Simple centred layout for login and registration (no sidebar).
export default function AuthLayout({ children }: { children: React.ReactNode }) {
  return (
    <div className="relative flex min-h-screen flex-col items-center justify-center px-4 py-10">
      {/* soft glow behind the card */}
      <div className="bg-primary/10 pointer-events-none absolute top-0 left-1/2 h-72 w-[36rem] -translate-x-1/2 rounded-full blur-3xl" aria-hidden />
      <Link href="/" className="relative mb-8 rounded-lg" aria-label="CloudDesk home">
        <Logo />
      </Link>
      <div className="relative w-full max-w-sm">{children}</div>
      <p className="text-muted-foreground relative mt-8 text-xs">Monitoring for small teams</p>
    </div>
  );
}
