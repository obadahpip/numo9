import { AppShell } from "@/components/AppShell";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { m } from "@/console/translations/messages";
import { TranslationsScreen } from "@/console/translations/TranslationsScreen";
import { getFormatMessage } from "@/i18n/server";

/** Platform console › Translations (X-01-T23), `/console/translations` (platform.console.view). */
export default async function ConsoleTranslationsPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/translations">
        <TranslationsScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
