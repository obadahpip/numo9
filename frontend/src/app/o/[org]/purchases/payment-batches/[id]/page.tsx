import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { BatchScreen } from "@/purchases/payments/BatchScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

/** A payment batch, `/o/:org/purchases/payment-batches/:id` (E-06-T13). */
export default async function PaymentBatchPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <BatchScreen org={org} id={id} />
    </AppShell>
  );
}
