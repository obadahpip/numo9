import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { HolidayCalendarLink } from "@/holidays/HolidayCalendarLink";
import {
  ConstantsInUsePanel,
  PayrollSettingsHeading,
} from "@/payroll/constants/ConstantsInUsePanel";
import { TablesInUsePanel } from "@/payroll/editions/TablesInUsePanel";
import { PayItemTypesLink } from "@/payroll/items/PayItemTypesLink";
import { PaySchedulesPanel } from "@/payroll/schedules/PaySchedulesPanel";
import { ORG_SLUG } from "@/routing/routes";
import { TransmitterSettingsPanel } from "@/yearend/TransmitterSettingsPanel";

interface Params {
  org: string;
}

/**
 * Payroll settings, `/o/:org/payroll/settings`: pay schedules with the period preview (N-02-T14,
 * `#pay-schedules`), the link to pay item types (N-03-T13), the "Constants in use" panel
 * (N-01-T07), the "Tables in use" panel (N-12-T15), the year-end transmitter settings
 * (N-08-T04) and the link to the statutory holiday calendar (N-13-T11).
 */
export default async function PayrollSettingsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <div className="flex flex-col gap-6 p-6">
        <PayrollSettingsHeading />
        <PaySchedulesPanel org={org} />
        <PayItemTypesLink org={org} />
        <ConstantsInUsePanel org={org} />
        <TablesInUsePanel org={org} />
        <TransmitterSettingsPanel org={org} />
        <HolidayCalendarLink org={org} />
      </div>
    </AppShell>
  );
}
