import { AlertsView } from "@/features/alerts/alerts-view";
import { getAlertsPage } from "@/services/alerts";

export default async function AlertsPage() {
  const data = await getAlertsPage();
  return <AlertsView {...data} />;
}
