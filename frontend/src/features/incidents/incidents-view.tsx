"use client";

import { CheckCircle2, Clock, Eye, Siren } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { Card, CardContent } from "@/components/ui/card";
import { formatDuration } from "@/lib/format";
import type { IncidentRecord } from "@/types/monitoring";
import { IncidentsTable, minutesBetween } from "./incidents-table";

export function IncidentsView({ incidents }: { incidents: IncidentRecord[] }) {
  const open = incidents.filter((i) => i.status === "open").length;
  const acked = incidents.filter((i) => i.status === "acknowledged").length;
  const resolved = incidents.filter((i) => i.resolved_at);
  const mttr = resolved.length ? Math.round(resolved.reduce((a, i) => a + minutesBetween(i.created_at, i.resolved_at!), 0) / resolved.length) : 0;

  return (
    <>
      <PageHeader title="Incidents" description="Problems that need a person. Acknowledge one to let your team know you're on it." />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Open" value={open} icon={Siren} tone={open ? "bad" : "neutral"} />
        <StatCard label="Acknowledged" value={acked} icon={Eye} tone="warn" />
        <StatCard label="Resolved" value={resolved.length} icon={CheckCircle2} tone="ok" />
        <StatCard label="Mean time to resolve" value={formatDuration(mttr)} icon={Clock} />
      </div>
      <Card className="mt-4 pt-4 pb-4">
        <CardContent className="px-0">
          <IncidentsTable incidents={incidents} />
        </CardContent>
      </Card>
    </>
  );
}
