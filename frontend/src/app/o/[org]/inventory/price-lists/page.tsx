import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PriceListsScreen } from "@/items/PriceListsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Price lists (H-01-T19), `/o/:org/inventory/price-lists`. */
export default async function PriceListsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/price-lists">
      <PriceListsScreen org={org} />
    </AppShell>
  );
}
