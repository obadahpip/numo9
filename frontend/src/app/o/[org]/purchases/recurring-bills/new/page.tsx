import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RecurringBillScreen } from "@/purchases/recurring/RecurringBillScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** New recurring bill, `/o/:org/purchases/recurring-bills/new` (E-03-T08). */
export default async function NewRecurringBillPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <RecurringBillScreen org={org} />
    </AppShell>
  );
}
