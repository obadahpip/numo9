import { AppShell } from "@/components/AppShell";
import { EditionsScreen } from "@/console/payrollEditions/EditionsScreen";
import { em } from "@/console/payrollEditions/messages";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/** Platform console → CRA payroll tables (N-12-T14), `/console/payroll-editions`
 * (platform.console.view; uploading needs platform.payroll_editions.manage). */
export default async function ConsolePayrollEditionsPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(em.crumb)}>
      <ConsoleFrame current="/console/payroll-editions">
        <EditionsScreen />
      </ConsoleFrame>
    </AppShell>
  );
}
