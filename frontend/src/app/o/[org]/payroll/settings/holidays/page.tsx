import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { HolidayCalendarEditor } from "@/holidays/HolidayCalendarEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Statutory holiday calendar editor (N-13-T11), `/o/:org/payroll/settings/holidays`. */
export default async function HolidayCalendarPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <div className="p-6">
        <HolidayCalendarEditor org={org} />
      </div>
    </AppShell>
  );
}
