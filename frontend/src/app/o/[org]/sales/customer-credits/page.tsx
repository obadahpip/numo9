import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { CustomerCreditsList } from "@/sales/payments/CustomerCreditsList";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Sales → Customer credits (D-05-T11), `/o/:org/sales/customer-credits` (`?customer=<id>`). */
export default async function CustomerCreditsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ customer?: string }>;
}) {
  const { org } = await params;
  const { customer } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <CustomerCreditsList
        org={org}
        customer={customer && ID.test(customer) ? customer : undefined}
      />
    </AppShell>
  );
}
