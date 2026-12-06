import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { TimesheetScreen } from "@/selfservice/ClaimsScreen";

interface Params {
  org: string;
}

/** Self-service timesheet (M-06-T10), `/o/:org/me/timesheets`: your own week. */
export default async function SelfServiceTimesheetPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ week?: string }>;
}) {
  const { org } = await params;
  const { week } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  const initialWeek = week && /^\d{4}-\d{2}-\d{2}$/.test(week) ? week : undefined;
  return (
    <AppShell org={org} modulePath="me">
      <TimesheetScreen org={org} initialWeek={initialWeek} />
    </AppShell>
  );
}
