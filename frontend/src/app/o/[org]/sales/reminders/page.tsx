import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ReminderTimelineEditor } from "@/sales/reminders/ReminderTimelineEditor";

interface Params {
  org: string;
}

/** Sales → Invoice reminders (D-07-T10), `/o/:org/sales/reminders`: the timeline editor. */
export default async function RemindersPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <ReminderTimelineEditor org={org} />
    </AppShell>
  );
}
