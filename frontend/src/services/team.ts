import { demoMembers, demoSettings } from "@/data/demo/team";
import { USE_API } from "@/lib/config";
import * as live from "./live";
import type { Member, Role, Settings } from "@/types/monitoring";

// Real endpoints when connected:
//   GET/POST /orgs/{org_id}/members, PATCH/DELETE /orgs/{org_id}/members/{user_id}
//   GET/PATCH /me, PATCH /orgs/{org_id}, GET/POST/DELETE /orgs/{org_id}/api-keys
const delay = (ms = 400) => new Promise((r) => setTimeout(r, ms));

export async function getMembers(): Promise<Member[]> {
  if (USE_API) return live.members();
  await delay();
  return demoMembers;
}

export async function getSettings(): Promise<Settings> {
  if (USE_API) return live.settings();
  await delay();
  return demoSettings;
}

// Who is looking (decides which buttons show) and the organization name.
export async function getTeamContext(): Promise<{ myRole: Role; orgName: string }> {
  if (USE_API) return live.teamContext();
  return { myRole: demoSettings.my_role, orgName: demoSettings.organization.name };
}
