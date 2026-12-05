import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ScenarioListPage } from "@/inventory/ScenarioPage";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Price scenarios (H-12-T12), `/o/:org/inventory/pricing/scenarios`. */
export default async function PriceScenariosPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/pricing/scenarios">
      <ScenarioListPage org={org} />
    </AppShell>
  );
}
