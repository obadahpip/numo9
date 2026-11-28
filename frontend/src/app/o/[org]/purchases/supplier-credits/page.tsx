import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { SupplierCreditList } from "@/purchases/credits/SupplierCreditList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Purchases → Supplier credits (E-03-T09), `/o/:org/purchases/supplier-credits`. */
export default async function SupplierCreditsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <SupplierCreditList org={org} />
    </AppShell>
  );
}
