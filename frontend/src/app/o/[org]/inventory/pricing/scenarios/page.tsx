import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ScenarioListPage } from "@/inventory/ScenarioPage";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Price scenarios (H-12-T12; compare selection H-12-T13), `/o/:org/inventory/pricing/scenarios`
 * (`?compare=<id>` preselects a scenario). */
export default async function PriceScenariosPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ compare?: string | string[] }>;
}) {
  const { org } = await params;
  const { compare } = await searchParams;
  const preselected = (Array.isArray(compare) ? compare : compare ? [compare] : []).filter(Boolean);
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/pricing/scenarios">
      <ScenarioListPage org={org} preselected={preselected} />
    </AppShell>
  );
}
