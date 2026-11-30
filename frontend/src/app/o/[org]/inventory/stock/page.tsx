import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { OnHandPivot } from "@/inventory/OnHandPivot";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** On-hand pivot (H-03-T10), `/o/:org/inventory/stock`. */
export default async function StockPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/stock">
      <OnHandPivot org={org} />
    </AppShell>
  );
}
