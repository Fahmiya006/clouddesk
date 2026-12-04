import type { Member, Settings } from "@/types/monitoring";

const ago = (min: number) => new Date(Date.now() - min * 60_000).toISOString();

export const demoMembers: Member[] = [
  { user_id: "usr-1", email: "dana.kim@acme.example", full_name: "Dana Kim", role: "owner", joined_at: ago(60 * 24 * 180), status: "active", last_active_at: ago(3) },
  { user_id: "usr-2", email: "sam.lee@acme.example", full_name: "Sam Lee", role: "admin", joined_at: ago(60 * 24 * 150), status: "active", last_active_at: ago(25) },
  { user_id: "usr-3", email: "priya.n@acme.example", full_name: "Priya Nair", role: "member", joined_at: ago(60 * 24 * 90), status: "active", last_active_at: ago(60 * 5) },
  { user_id: "usr-4", email: "omar.h@acme.example", full_name: "Omar Haddad", role: "member", joined_at: ago(60 * 24 * 40), status: "active", last_active_at: ago(60 * 26) },
  { user_id: "usr-5", email: "lena.w@acme.example", full_name: "Lena Weber", role: "viewer", joined_at: ago(60 * 24 * 12), status: "active", last_active_at: ago(60 * 24 * 3) },
  { user_id: "usr-6", email: "contractor@partner.example", full_name: "", role: "viewer", joined_at: ago(60 * 24 * 1), status: "invited", last_active_at: null },
];

export const demoSettings: Settings = {
  profile: { full_name: "Dana Kim", email: "dana.kim@acme.example", timezone: "Asia/Kolkata" },
  organization: { id: "org-1", name: "Acme Cloud", slug: "acme-cloud", plan: "Free" },
  notifications: { email: true, slack_webhook_set: true, daily_summary: false, notify_on: "critical" },
  api_keys: [
    { id: "key-1", name: "CI pipeline", prefix: "cd_live_4f9a", created_at: ago(60 * 24 * 60), last_used_at: ago(45) },
    { id: "key-2", name: "Grafana export", prefix: "cd_live_b21c", created_at: ago(60 * 24 * 20), last_used_at: null },
  ],
  my_role: "owner",
};
