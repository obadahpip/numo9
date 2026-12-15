import { AppShell } from "@/components/AppShell";
import { c } from "@/console/companion-apps/messages";
import { RegistryScreen } from "@/console/companion-apps/RegistryScreen";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → Companion apps (W-02-T23), `/console/companion-apps` (platform.apps.manage). */
export default async function ConsoleCompanionAppsPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(c.crumb)}>
      <ConsoleFrame current="/console/companion-apps">
        <RegistryScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
