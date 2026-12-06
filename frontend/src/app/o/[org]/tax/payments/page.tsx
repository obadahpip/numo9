import { notFound } from "next/navigation";

import { Gated } from "@/catalogue/Gated";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { TaxPaymentsPage } from "@/tax/payments/TaxPaymentsPage";

interface Params {
  org: string;
}

interface Search {
  obligation?: string;
}

/** Tax → Tax payments (G-09-T28), `/o/:org/tax/payments` (`?obligation=` opens its review). */
export default async function TaxPaymentsRoute({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Search>;
}) {
  const { org } = await params;
  const { obligation } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="tax/payments">
      {/* Part of the Tax product (feature tax.payments.read); elsewhere the locked panel. */}
      <Gated feature="tax.payments.read" headingLevel={1}>
        <TaxPaymentsPage org={org} obligation={obligation} />
      </Gated>
    </AppShell>
  );
}
