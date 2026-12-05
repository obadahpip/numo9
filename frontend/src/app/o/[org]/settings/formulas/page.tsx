import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { FormulaRegistry } from "@/formulas/FormulaRegistry";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Formula Registry (H-11-T06), `/o/:org/settings/formulas`. */
export default async function FormulasPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/formulas">
      <SettingsLayout org={org} section="settings/formulas">
        <FormulaRegistry org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
