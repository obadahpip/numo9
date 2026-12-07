import { MoneySection } from "@/portal/money/MoneyTabs";
import { PortalInvoices } from "@/portal/money/PortalInvoices";

/** `/portal/<org>/money` — invoices (O-05-T06). */
export default function PortalMoneyPage() {
  return (
    <MoneySection tab="invoices">
      <PortalInvoices />
    </MoneySection>
  );
}
