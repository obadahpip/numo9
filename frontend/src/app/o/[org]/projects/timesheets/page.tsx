import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { WeekGrid } from "@/timesheets/WeekGrid";

interface Params {
  org: string;
}

/** Weekly timesheet (J-02-T08), `/o/:org/projects/timesheets` (`?week=YYYY-MM-DD`). */
export default async function TimesheetPage({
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
    <AppShell org={org} modulePath="projects/timesheets">
      <WeekGrid org={org} initialWeek={initialWeek} />
    </AppShell>
  );
}
