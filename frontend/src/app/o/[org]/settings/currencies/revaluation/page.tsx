import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RevaluationWizard } from "@/currencies/RevaluationWizard";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Currencies → Revalue foreign balances (R-02-T10),
 * `/o/:org/settings/currencies/revaluation`. */
export default async function RevaluationPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/currencies">
      <SettingsLayout org={org} section="settings/currencies">
        <RevaluationWizard org={org} canPost />
      </SettingsLayout>
    </AppShell>
  );
}
