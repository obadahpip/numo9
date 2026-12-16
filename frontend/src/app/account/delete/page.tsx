import { AppShell } from "@/components/AppShell";
import { DeleteAccountScreen } from "@/profile/DeleteAccountScreen";

/**
 * Profile › Delete my account (Y-04-T08), `/account/delete` — the account-deletion URL of the
 * Google Play listing (mobile/store/listing `urls.accountDeletion`); same request as the app's
 * Settings › Delete my account.
 */
export default function DeleteAccountPage() {
  return (
    <AppShell>
      <DeleteAccountScreen />
    </AppShell>
  );
}
