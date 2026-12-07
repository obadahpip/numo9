import { AccountSection } from "@/portal/account/AccountTabs";
import { PortalPackage } from "@/portal/account/PortalPackage";

/** `/portal/<org>/account` — the Numo9 package panel (O-05-T09). */
export default function PortalAccountPage() {
  return (
    <AccountSection tab="package">
      <PortalPackage />
    </AccountSection>
  );
}
