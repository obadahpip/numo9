import { AppShell } from "@/components/AppShell";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { m } from "@/console/support/messages";
import { SupportScreen } from "@/console/support/SupportScreen";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → Support (T-05H-T09), `/console/support` (platform.support.view). */
export default async function ConsoleSupportPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/support">
        <SupportScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
