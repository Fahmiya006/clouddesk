import { cn } from "@/lib/utils";

// The CloudDesk mark: a geometric cloud with a heartbeat pulse inside.
// Drawn on a 24px grid with a 2px stroke (like the lucide icons around it) and
// coloured with currentColor, so it follows text colour. app/icon.svg is the same shape.
export function CloudPulseMark({ className, strokeWidth = 2 }: { className?: string; strokeWidth?: number }) {
  return (
    <svg
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={strokeWidth}
      strokeLinecap="round"
      strokeLinejoin="round"
      className={cn("size-4", className)}
      aria-hidden
    >
      <path d="M7 19a4 4 0 0 1-.6-7.96 5.5 5.5 0 0 1 10.8-1.54A4.75 4.75 0 0 1 17 19Z" />
      <path d="M7.5 14.5h2.25l1.5-3 2 5 1.5-2h1.75" />
    </svg>
  );
}

export function Logo({ className }: { className?: string }) {
  return (
    <span className={cn("flex items-center gap-2.5", className)}>
      <span className="bg-primary/15 text-primary ring-primary/20 grid size-8 place-items-center rounded-lg ring-1 ring-inset">
        <CloudPulseMark className="size-[18px]" />
      </span>
      <span className="text-[15px] font-semibold tracking-tight">CloudDesk</span>
    </span>
  );
}
