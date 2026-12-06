import { PageHeader } from "@/components/common/page-header";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { AppHealth } from "@/features/dashboard/app-health";
import { IncidentsTable } from "@/features/incidents/incidents-table";
import { MetricsPanel } from "@/features/dashboard/metrics-panel";
import { RecentAlerts } from "@/features/dashboard/recent-alerts";
import { SummaryCards } from "@/features/dashboard/summary-cards";
import { PlanUsage } from "@/features/billing/plan-usage";
import { getBilling } from "@/services/billing";
import { getDashboardData } from "@/services/dashboard";

// While this function waits for data, Next.js shows loading.tsx.
// If it throws, Next.js shows error.tsx.
export default async function DashboardPage() {
  const [data, billing] = await Promise.all([getDashboardData(), getBilling()]);

  return (
    <>
      <PageHeader title="Overview" description="Health of your infrastructure at a glance." />

      <SummaryCards summary={data.summary} />

      <div className="mt-4">
        <PlanUsage billing={billing} />
      </div>

      <div className="mt-8">
        <MetricsPanel metrics={data.metrics} sidePanel={<RecentAlerts alerts={data.alerts} />} />
      </div>

      <AppHealth applications={data.applications} />

      <Card className="mt-4 pb-4">
        <CardHeader>
          <CardTitle>Recent incidents</CardTitle>
          <CardDescription>Search, filter and sort. Click a column title to sort.</CardDescription>
        </CardHeader>
        <CardContent className="px-0">
          <IncidentsTable incidents={data.incidents} pageSize={5} />
        </CardContent>
      </Card>
    </>
  );
}
