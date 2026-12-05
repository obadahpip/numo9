import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { BatchBuilderScreen } from "@/purchases/payments/BatchBuilderScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

const ISO_DATE = /^\d{4}-\d{2}-\d{2}$/;

/**
 * The batch builder, `/o/:org/purchases/payment-batches/new` (E-06-T12); `?date=` and `?q=` start
 * it on a payment date and a search (FN-04-T14, the bill's "pay now or later" actions).
 */
export default async function NewPaymentBatchPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const query = await searchParams;
  const date = typeof query.date === "string" && ISO_DATE.test(query.date) ? query.date : undefined;
  const search = typeof query.q === "string" ? query.q.slice(0, 100) : undefined;
  return (
    <AppShell org={org}>
      <BatchBuilderScreen org={org} date={date} search={search} />
    </AppShell>
  );
}
