import { AppShell } from "@/components/AppShell";
import { CutoverScreen } from "@/console/cutover/CutoverScreen";
import { m } from "@/console/cutover/messages";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → Cut-over checklist (T-05-T02), `/console/cutover`. */
export default async function ConsoleCutoverPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/cutover">
        <CutoverScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
