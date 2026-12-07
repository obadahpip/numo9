import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RefundsDisputesScreen } from "@/refunds-disputes/RefundsDisputesScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Sales ▸ Refunds & disputes (P-05-T08), `/o/:org/sales/refunds-disputes`. */
export default async function RefundsDisputesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <RefundsDisputesScreen org={org} />
    </AppShell>
  );
}
