import { TeamView } from "@/features/team/team-view";
import { getMembers, getTeamContext } from "@/services/team";

export default async function TeamPage() {
  const [members, ctx] = await Promise.all([getMembers(), getTeamContext()]);
  return <TeamView initial={members} myRole={ctx.myRole} orgName={ctx.orgName} />;
}
