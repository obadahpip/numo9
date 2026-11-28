import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RecurringBillList } from "@/purchases/recurring/RecurringBillList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Purchases → Recurring bills (E-03-T08), `/o/:org/purchases/recurring-bills`. */
export default async function RecurringBillsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <RecurringBillList org={org} />
    </AppShell>
  );
}
