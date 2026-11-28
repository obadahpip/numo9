import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { InvoiceList, isInvoiceTab } from "@/sales/invoices/InvoiceList";

interface Params {
  org: string;
}

/** Sales → Invoices (D-06-T10), `/o/:org/sales/invoices`: the status tabs and Credit notes;
 * `?tab=credit_notes` opens on the credit notes. */
export default async function InvoicesPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ tab?: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const { tab } = await searchParams;
  return (
    <AppShell org={org}>
      <InvoiceList org={org} initialTab={isInvoiceTab(tab) ? tab : "all"} />
    </AppShell>
  );
}
