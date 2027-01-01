import { AppShell } from "@/components/AppShell";
import { pm } from "@/console/practices/messages";
import { PracticesScreen } from "@/console/practices/PracticesScreen";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → Practices (U-06-T03), `/console/practices`. */
export default async function ConsolePracticesPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(pm.crumb)}>
      <ConsoleFrame current="/console/practices">
        <PracticesScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
