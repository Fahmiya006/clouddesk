import { AnalyticsView } from "@/features/analytics/analytics-view";
import { getAnalytics } from "@/services/analytics";

export default async function AnalyticsPage() {
  const data = await getAnalytics();
  return <AnalyticsView data={data} />;
}
