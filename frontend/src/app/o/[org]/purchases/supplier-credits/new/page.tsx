import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { SupplierCreditScreen } from "@/purchases/credits/SupplierCreditScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** New supplier credit, `/o/:org/purchases/supplier-credits/new` (E-03-T09). */
export default async function NewSupplierCreditPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <SupplierCreditScreen org={org} />
    </AppShell>
  );
}
