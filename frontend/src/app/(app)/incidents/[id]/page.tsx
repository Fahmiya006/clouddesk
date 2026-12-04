import { notFound } from "next/navigation";
import { IncidentDetail } from "@/features/incidents/incident-detail";
import { getIncident } from "@/services/alerts";

export default async function IncidentPage({ params }: { params: Promise<{ id: string }> }) {
  const { id } = await params;
  const data = await getIncident(id);
  if (!data) notFound();
  return <IncidentDetail {...data} />;
}
