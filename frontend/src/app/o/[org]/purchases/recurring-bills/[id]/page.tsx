import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RecurringBillScreen } from "@/purchases/recurring/RecurringBillScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Purchases → one recurring bill (E-03-T08), `/o/:org/purchases/recurring-bills/:id`. */
export default async function RecurringBillPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org}>
      <RecurringBillScreen org={org} id={id} />
    </AppShell>
  );
}
