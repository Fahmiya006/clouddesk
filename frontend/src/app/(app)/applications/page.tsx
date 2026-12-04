import { ApplicationsView } from "@/features/applications/applications-view";
import { getMonitors } from "@/services/monitors";

export default async function ApplicationsPage() {
  const monitors = await getMonitors();
  return <ApplicationsView initial={monitors} />;
}
