import { MoneySection } from "@/portal/money/MoneyTabs";
import { PortalTaxes } from "@/portal/money/PortalTaxes";

/** `/portal/<org>/money/taxes` — tax payments (O-05-T07). */
export default function PortalTaxesPage() {
  return (
    <MoneySection tab="taxes">
      <PortalTaxes />
    </MoneySection>
  );
}
