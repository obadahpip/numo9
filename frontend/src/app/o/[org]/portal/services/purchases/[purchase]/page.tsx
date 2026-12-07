import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PurchaseOutcome } from "@/portal-services/PurchaseOutcome";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  purchase: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** After Stripe Checkout (P-03-T09), `/o/:org/portal/services/purchases/:purchase`. */
export default async function PortalPurchasePage({ params }: { params: Promise<Params> }) {
  const { org, purchase } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(purchase)) notFound();
  return (
    <AppShell org={org}>
      <PurchaseOutcome org={org} purchase={purchase} />
    </AppShell>
  );
}
