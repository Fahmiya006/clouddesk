import { CheckCircle2, AlertTriangle, XCircle, Server as ServerIcon } from "lucide-react";
import { PageHeader } from "@/components/common/page-header";
import { StatCard } from "@/components/common/stat-card";
import { Card, CardContent } from "@/components/ui/card";
import { PlanUsage } from "@/features/billing/plan-usage";
import { AddServerSheet } from "@/features/servers/add-server-sheet";
import { ServersTable } from "@/features/servers/servers-table";
import { serverHealth } from "@/lib/health";
import { getBilling } from "@/services/billing";
import { getServers } from "@/services/servers";

export default async function ServersPage() {
  const [servers, billing] = await Promise.all([getServers(), getBilling()]);
  const count = (h: string) => servers.filter((s) => serverHealth(s) === h).length;

  return (
    <>
      <PageHeader
        title="Servers"
        description="Every machine running the CloudDesk agent. Click a server for details."
        actions={<AddServerSheet billing={billing} />}
      />
      <PlanUsage billing={billing} className="mb-4" />
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <StatCard label="Total" value={servers.length} icon={ServerIcon} tone="brand" />
        <StatCard label="Healthy" value={count("healthy")} icon={CheckCircle2} tone="ok" />
        <StatCard label="Warning" value={count("warning")} icon={AlertTriangle} tone="warn" />
        <StatCard label="Critical" value={count("critical")} icon={XCircle} tone="bad" />
      </div>
      <Card className="mt-4 pt-4 pb-4">
        <CardContent className="px-0">
          <ServersTable servers={servers} />
        </CardContent>
      </Card>
    </>
  );
}
