import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LeaveCalendarScreen } from "@/leave/LeaveCalendarScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Leave calendar (M-03-T11), `/o/:org/people/leave`. */
export default async function LeaveCalendarPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/leave">
      <LeaveCalendarScreen org={org} />
    </AppShell>
  );
}
