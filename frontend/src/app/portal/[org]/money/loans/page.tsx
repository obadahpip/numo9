import { MoneySection } from "@/portal/money/MoneyTabs";
import { PortalLoans } from "@/portal/money/PortalLoans";

/** `/portal/<org>/money/loans` — loans [v2.1] (O-05-T08). */
export default function PortalLoansPage() {
  return (
    <MoneySection tab="loans">
      <PortalLoans />
    </MoneySection>
  );
}
