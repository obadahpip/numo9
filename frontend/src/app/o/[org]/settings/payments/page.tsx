import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { PaymentsSettingsScreen } from "@/payments/PaymentsSettingsScreen";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Payments (P-01-T14), `/o/:org/settings/payments`: Stripe Connect onboarding,
 * status, payment methods and the accounts online payments post to. */
export default async function PaymentsSettingsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/payments">
      <SettingsLayout org={org} section="settings/payments">
        <Suspense>
          <PaymentsSettingsScreen org={org} />
        </Suspense>
      </SettingsLayout>
    </AppShell>
  );
}
