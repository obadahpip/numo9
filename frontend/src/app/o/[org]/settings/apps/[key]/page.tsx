import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AppDetailPage } from "@/companion-apps/AppDetailPage";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
  key: string;
}

const KEY = /^[a-z][a-z0-9_-]{1,29}$/;

/** Settings › Numo9 apps › one app (W-02-T20 … T22), `/o/:org/settings/apps/:key`. */
export default async function Numo9AppPage({ params }: { params: Promise<Params> }) {
  const { org, key } = await params;
  if (!ORG_SLUG.test(org) || !KEY.test(key)) notFound();
  return (
    <AppShell org={org} modulePath="settings/apps">
      <SettingsLayout org={org} section="settings/apps">
        <AppDetailPage org={org} appKey={key} />
      </SettingsLayout>
    </AppShell>
  );
}
