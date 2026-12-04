import { SettingsView } from "@/features/settings/settings-view";
import { getSettings } from "@/services/team";

export default async function SettingsPage() {
  const settings = await getSettings();
  return <SettingsView settings={settings} />;
}
