import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ReturnsScreen } from "@/tax/returns/ReturnsScreen";

interface Params {
  org: string;
}

/** Tax → QST returns (G-04-T08): the shared returns screen for the QST registration. */
export default async function QstReturnsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      {/* Same feature as the GST/HST returns (tax.returns); hidden, not gated, outside Quebec. */}
      <Gated feature="tax.returns.read" headingLevel={1}>
        <ReturnsScreen org={org} kind="qst" />
      </Gated>
    </AppShell>
  );
}
