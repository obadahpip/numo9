import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { CorporateTax } from "@/tax/corporate/CorporateTax";

interface Params {
  org: string;
  year: string;
}

/** Tax → Corporate tax of a tax year (G-08-T15), `/o/:org/tax/corporate/:year`. */
export default async function CorporateTaxPage({ params }: { params: Promise<Params> }) {
  const { org, year } = await params;
  if (!ORG_SLUG.test(org) || !/^\d{4}$/.test(year)) notFound();
  return (
    <AppShell org={org} modulePath="tax/corporate">
      {/* Part of the Tax product (feature tax.corporate.read); elsewhere the locked panel. */}
      <Gated feature="tax.corporate.read" headingLevel={1}>
        <CorporateTax org={org} year={Number(year)} />
      </Gated>
    </AppShell>
  );
}
