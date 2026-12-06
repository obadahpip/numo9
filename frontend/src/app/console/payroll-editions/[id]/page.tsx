import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { EditionDetailScreen } from "@/console/payrollEditions/EditionDetailScreen";
import { em } from "@/console/payrollEditions/messages";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Platform console → CRA payroll tables → one edition (N-12-T14): validation report, diff
 * viewer, activate dialog. */
export default async function ConsolePayrollEditionPage({
  params,
}: {
  params: Promise<{ id: string }>;
}) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(em.crumb)}>
      <ConsoleFrame current="/console/payroll-editions">
        <EditionDetailScreen id={id} />
      </ConsoleFrame>
    </AppShell>
  );
}
