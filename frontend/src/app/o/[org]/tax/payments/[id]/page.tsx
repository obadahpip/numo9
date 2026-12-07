import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { PaymentDetailScreen } from "@/tax/payments/PaymentDetailScreen";

interface Params {
  org: string;
  id: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Tax → Tax payments → a payment (G-09-T31), `/o/:org/tax/payments/:id`. */
export default async function TaxPaymentRoute({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !UUID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="tax/payments">
      <Gated feature="tax.payments.read" headingLevel={1}>
        <PaymentDetailScreen org={org} id={id} />
      </Gated>
    </AppShell>
  );
}
