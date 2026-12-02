import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { CombinedReturns } from "@/tax/returns/CombinedReturns";

interface Params {
  org: string;
}

/** Tax → GST/HST and QST returns side by side, each with its own frequency (G-04-T09). */
export default async function CombinedReturnsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      <Gated feature="tax.returns.read" headingLevel={1}>
        <CombinedReturns org={org} />
      </Gated>
    </AppShell>
  );
}
