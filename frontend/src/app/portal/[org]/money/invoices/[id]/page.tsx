import { MoneySection } from "@/portal/money/MoneyTabs";
import { InvoiceVersion } from "@/portal/money/InvoiceVersion";

/** `/portal/<org>/money/invoices/<id>[?revision=n]` — one invoice version (O-05-T06). */
export default async function PortalInvoicePage({
  params,
  searchParams,
}: {
  params: Promise<{ id: string }>;
  searchParams: Promise<{ revision?: string }>;
}) {
  const [{ id }, { revision: raw }] = await Promise.all([params, searchParams]);
  const revision = raw !== undefined && /^\d+$/.test(raw) ? Number(raw) : undefined;
  return (
    <MoneySection tab="invoices">
      <InvoiceVersion id={id} revision={revision} />
    </MoneySection>
  );
}
