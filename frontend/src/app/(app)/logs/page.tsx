import { LogsView } from "@/features/logs/logs-view";
import { getLogs } from "@/services/logs";

export default async function LogsPage() {
  const logs = await getLogs();
  return <LogsView logs={logs} />;
}
