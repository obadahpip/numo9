import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AppsCatalogue } from "@/companion-apps/AppsCatalogue";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings › Numo9 apps (W-02-T19), `/o/:org/settings/apps`: Numo9's own companion apps. */
export default async function Numo9AppsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/apps">
      <SettingsLayout org={org} section="settings/apps">
        <AppsCatalogue org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
