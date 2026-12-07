import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DevelopersScreen } from "@/developers/DevelopersScreen";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Developers (W-01-T28), `/o/:org/settings/developers`. */
export default async function DevelopersPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/developers">
      <SettingsLayout org={org} section="settings/developers">
        <DevelopersScreen org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
