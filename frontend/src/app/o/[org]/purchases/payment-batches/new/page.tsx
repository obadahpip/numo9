import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { BatchBuilderScreen } from "@/purchases/payments/BatchBuilderScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** The batch builder, `/o/:org/purchases/payment-batches/new` (E-06-T12). */
export default async function NewPaymentBatchPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <BatchBuilderScreen org={org} />
    </AppShell>
  );
}
