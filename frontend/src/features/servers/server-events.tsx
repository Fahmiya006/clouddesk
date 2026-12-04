import { Bell, Power, Rocket, Siren } from "lucide-react";
import { cn } from "@/lib/utils";
import { timeAgo } from "@/lib/format";
import type { ServerEvent } from "@/types/monitoring";

const icons = { alert: Bell, incident: Siren, status: Power, deploy: Rocket };
const tones: Record<ServerEvent["severity"], string> = {
  critical: "bg-bad/12 text-bad",
  warning: "bg-warn/12 text-warn",
  info: "bg-secondary text-muted-foreground",
};

// A vertical timeline of what happened on this server.
export function ServerEvents({ events }: { events: ServerEvent[] }) {
  return (
    <ol className="relative space-y-5 before:absolute before:top-2 before:bottom-2 before:left-[15px] before:w-px before:bg-border">
      {events.map((e) => {
        const Icon = icons[e.kind];
        return (
          <li key={e.id} className="relative flex gap-3">
            <span className={cn("relative grid size-8 shrink-0 place-items-center rounded-full ring-4 ring-card", tones[e.severity])}>
              <Icon className="size-3.5" />
            </span>
            <div className="pt-1">
              <p className="text-sm">{e.message}</p>
              <p className="text-muted-foreground mt-0.5 text-xs" suppressHydrationWarning>
                {timeAgo(e.at)}
              </p>
            </div>
          </li>
        );
      })}
    </ol>
  );
}
