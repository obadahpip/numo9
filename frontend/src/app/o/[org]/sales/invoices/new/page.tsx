import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { InvoiceScreen } from "@/sales/invoices/InvoiceScreen";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

const one = (value: string | string[] | undefined) =>
  typeof value === "string" && ID.test(value) ? value : undefined;

/** New invoice, `/o/:org/sales/invoices/new` — where quick-create N I lands (D-03a-T13, T17);
 * `?customer=<id>&billable=<project id>` is "Invoice unbilled" from a project (J-03-T08): the
 * customer chosen and the billable items picker opened on the project. */
export default async function NewInvoicePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ customer?: string | string[]; billable?: string | string[] }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const query = await searchParams;
  return (
    <AppShell org={org}>
      <InvoiceScreen
        org={org}
        customer={one(query.customer)}
        billableProject={one(query.billable)}
      />
    </AppShell>
  );
}
