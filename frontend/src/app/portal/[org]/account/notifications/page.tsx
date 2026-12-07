import { AccountSection } from "@/portal/account/AccountTabs";
import { PortalNotifications } from "@/portal/account/PortalNotifications";

/** `/portal/<org>/account/notifications` — notification settings (O-05-T17). */
export default function PortalNotificationsPage() {
  return (
    <AccountSection tab="notifications">
      <PortalNotifications />
    </AccountSection>
  );
}
