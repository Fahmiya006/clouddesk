import { demoServers } from "@/data/demo/servers";
import { USE_API } from "@/lib/config";
import { PLANS } from "@/lib/plans";
import * as live from "./live";
import type { Billing } from "@/types/monitoring";

// GET /api/v1/orgs/{org_id}/billing: the plan, how many servers it allows and how many are used.
export async function getBilling(): Promise<Billing> {
  if (USE_API) return live.billing();
  // Demo data has more servers than Free allows, so the demo org is on Pro.
  const plan = PLANS[1];
  return {
    plan,
    usage: { servers: demoServers.length, max_servers: plan.max_servers },
    plans: PLANS,
    can_change_plan: true,
    contact_email: "",
  };
}
