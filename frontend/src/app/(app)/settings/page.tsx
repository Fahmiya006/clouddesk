import { SettingsView } from "@/features/settings/settings-view";
import { getBilling } from "@/services/billing";
import { getSettings } from "@/services/team";

export default async function SettingsPage() {
  const [settings, billing] = await Promise.all([getSettings(), getBilling()]);
  return <SettingsView settings={settings} billing={billing} />;
}
