import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import {
  ConstantsInUsePanel,
  PayrollSettingsHeading,
} from "@/payroll/constants/ConstantsInUsePanel";
import { PaySchedulesPanel } from "@/payroll/schedules/PaySchedulesPanel";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Payroll settings, `/o/:org/payroll/settings`: pay schedules with the period preview
 * (N-02-T14, `#pay-schedules`) and the "Constants in use" panel (N-01-T07). */
export default async function PayrollSettingsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <div className="flex flex-col gap-6 p-6">
        <PayrollSettingsHeading />
        <PaySchedulesPanel org={org} />
        <ConstantsInUsePanel org={org} />
      </div>
    </AppShell>
  );
}
