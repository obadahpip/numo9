import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { ReceivePaymentPage } from "@/sales/payments/ReceivePaymentPage";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Sales → Receive payment (D-05-T09), `/o/:org/sales/payments/new`; `?invoice=<id>` is Record
 * payment from that invoice, prefilled (D-05-T10). */
export default async function NewPaymentPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ invoice?: string }>;
}) {
  const { org } = await params;
  const { invoice } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <ReceivePaymentPage org={org} invoice={invoice && ID.test(invoice) ? invoice : undefined} />
    </AppShell>
  );
}
