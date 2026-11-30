import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { CurrenciesScreen } from "@/currencies/CurrenciesScreen";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Currencies (R-01-T09), `/o/:org/settings/currencies`. */
export default async function CurrenciesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/currencies">
      <SettingsLayout org={org} section="settings/currencies">
        <CurrenciesScreen org={org} canManage />
      </SettingsLayout>
    </AppShell>
  );
}
