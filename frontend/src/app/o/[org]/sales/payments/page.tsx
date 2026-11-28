import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { PaymentsList } from "@/sales/payments/PaymentsList";

interface Params {
  org: string;
}

/** Sales → Payments received (D-05-T09), `/o/:org/sales/payments`. */
export default async function PaymentsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <PaymentsList org={org} />
    </AppShell>
  );
}
