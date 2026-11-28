import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { InvoiceScreen } from "@/sales/invoices/InvoiceScreen";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Sales → one invoice (D-03a-T13), `/o/:org/sales/invoices/:id`; `?revision=n` opens one of its
 * revisions (D-03b-T20). */
export default async function InvoicePage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ revision?: string | string[] }>;
}) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  const wanted = (await searchParams).revision;
  const revision = typeof wanted === "string" && /^\d+$/.test(wanted) ? Number(wanted) : undefined;
  return (
    <AppShell org={org}>
      <InvoiceScreen org={org} id={id} revision={revision} />
    </AppShell>
  );
}
