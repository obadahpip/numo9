import { AppShell } from "@/components/AppShell";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { m } from "@/console/uat/messages";
import { UatScreen } from "@/console/uat/UatScreen";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → UAT sign-off sheet (T-02-T04), `/console/uat` (uat.test). */
export default async function ConsoleUatPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/uat">
        <UatScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
