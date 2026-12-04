import { IncidentsView } from "@/features/incidents/incidents-view";
import { getIncidents } from "@/services/alerts";

export default async function IncidentsPage() {
  const incidents = await getIncidents();
  return <IncidentsView incidents={incidents} />;
}
