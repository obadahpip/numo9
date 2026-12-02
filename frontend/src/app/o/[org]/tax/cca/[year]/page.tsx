import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { CcaSchedule } from "@/tax/cca/CcaSchedule";

interface Params {
  org: string;
  year: string;
}

/** Tax → CCA schedule of a tax year (I-03-T20), `/o/:org/tax/cca/:year`. */
export default async function CcaSchedulePage({ params }: { params: Promise<Params> }) {
  const { org, year } = await params;
  if (!ORG_SLUG.test(org) || !/^\d{4}$/.test(year)) notFound();
  return (
    <AppShell org={org} modulePath="tax/cca">
      {/* Part of the Tax product (feature tax.cca.read); elsewhere the locked panel. */}
      <Gated feature="tax.cca.read" headingLevel={1}>
        <CcaSchedule org={org} year={Number(year)} />
      </Gated>
    </AppShell>
  );
}
