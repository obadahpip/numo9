import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { BatchList } from "@/purchases/payments/BatchList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Purchases → Batch payments (E-06-T12), `/o/:org/purchases/payment-batches`. */
export default async function PaymentBatchesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <BatchList org={org} />
    </AppShell>
  );
}
