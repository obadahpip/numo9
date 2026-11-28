import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ReceivePaymentPage } from "@/sales/payments/ReceivePaymentPage";

interface Params {
  org: string;
}

/** Sales → Receive payment (D-05-T09), `/o/:org/sales/payments/new`. */
export default async function NewPaymentPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <ReceivePaymentPage org={org} />
    </AppShell>
  );
}
