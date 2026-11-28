import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { SupplierCreditScreen } from "@/purchases/credits/SupplierCreditScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Purchases → one supplier credit (E-03-T09), `/o/:org/purchases/supplier-credits/:id`. */
export default async function SupplierCreditPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org}>
      <SupplierCreditScreen org={org} id={id} />
    </AppShell>
  );
}
