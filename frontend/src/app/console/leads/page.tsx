import { AppShell } from "@/components/AppShell";
import { LeadsScreen } from "@/console/leads/LeadsScreen";
import { m } from "@/console/leads/messages";
import { ConsoleFrame } from "@/console/shell/ConsoleFrame";
import { getFormatMessage } from "@/i18n/server";

/**
 * Platform console → Leads (Q-02-T08), `/console/leads`: the website's enquiries for Platform
 * owners (platform.leads.manage) — filters, status, assignee, CSV export. `?lead=<id>` (the link in
 * the team notification email) highlights that lead.
 */
export default async function ConsoleLeadsPage({
  searchParams,
}: {
  searchParams: Promise<{ lead?: string }>;
}) {
  const [fm, { lead }] = await Promise.all([getFormatMessage(), searchParams]);
  return (
    <AppShell section={fm(m.crumb)}>
      <ConsoleFrame current="/console/leads">
        <LeadsScreen highlight={typeof lead === "string" ? lead : null} />
      </ConsoleFrame>
    </AppShell>
  );
}
