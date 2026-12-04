import { demoLogs } from "@/data/demo/logs";
import { redactAttributes, redactText } from "@/lib/redact";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { LogRecord } from "@/types/monitoring";

// Demo: returns the last 7 days and the page filters in the browser.
// Real API (cursor pagination, filters done by the database using an index on
// (org_id, timestamp DESC) plus level/service):
//   GET /api/v1/orgs/{org_id}/logs?from=&to=&level=error,critical&service=api&q=timeout&limit=50&cursor=…
export async function getLogs(): Promise<LogRecord[]> {
  if (USE_API) return live.logs();
  await new Promise((r) => setTimeout(r, 500));
  return demoLogs().map((l) => ({ ...l, message: redactText(l.message), attributes: redactAttributes(l.attributes) }));
}
