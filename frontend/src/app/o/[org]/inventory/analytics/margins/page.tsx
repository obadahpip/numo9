import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { MarginsPricing } from "@/inventory/MarginsPricing";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Margins & pricing (H-12-T11), `/o/:org/inventory/analytics/margins`. */
export default async function MarginsPricingPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/analytics/margins">
      <MarginsPricing org={org} />
    </AppShell>
  );
}
