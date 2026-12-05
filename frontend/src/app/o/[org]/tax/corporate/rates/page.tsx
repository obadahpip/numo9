import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { RatesScreen } from "@/tax/corporate/rates/RatesScreen";

interface Params {
  org: string;
}

/** Tax → Corporate tax → Rates (G-08-T17), `/o/:org/tax/corporate/rates`: the rates read-only
 * and override proposals. */
export default async function CorporateTaxRatesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="tax/corporate">
      <Gated feature="tax.corporate.read" headingLevel={1}>
        <RatesScreen mode="organisation" org={org} />
      </Gated>
    </AppShell>
  );
}
