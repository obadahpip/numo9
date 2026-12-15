import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { m } from "@/support/messages";
import { MyRequests } from "@/support/MyRequests";

/** Help › My requests (T-05H-T06), `/help/requests`: the user's support requests and status. */
export default async function MyRequestsPage() {
  const fm = await getFormatMessage();
  return (
    <AppShell section={fm(m.requestsCrumb)}>
      <MyRequests />
    </AppShell>
  );
}
