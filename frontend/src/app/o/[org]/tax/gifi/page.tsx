import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { GifiScreen } from "@/tax/gifi/GifiScreen";

interface Params {
  org: string;
}

/** Tax → GIFI mapping and the T2 export (G-07-T09, T10), `/o/:org/tax/gifi`. */
export default async function GifiPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="tax/gifi">
      {/* Part of the Tax product (feature tax.gifi.read); elsewhere the locked panel. */}
      <Gated feature="tax.gifi.read" headingLevel={1}>
        <GifiScreen org={org} />
      </Gated>
    </AppShell>
  );
}
