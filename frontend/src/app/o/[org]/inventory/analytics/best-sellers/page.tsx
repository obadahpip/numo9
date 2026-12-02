import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { BestSellers } from "@/inventory/BestSellers";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Best sellers (H-09-T09), `/o/:org/inventory/analytics/best-sellers`. */
export default async function BestSellersPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/analytics/best-sellers">
      <BestSellers org={org} />
    </AppShell>
  );
}
