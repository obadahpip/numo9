import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ScenarioCompare } from "@/inventory/ScenarioCompare";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Compare price scenarios (H-12-T13), `/o/:org/inventory/pricing/scenarios/compare?ids=a,b,c`. */
export default async function CompareScenariosPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ ids?: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const { ids } = await searchParams;
  return (
    <AppShell org={org} modulePath="inventory/pricing/scenarios">
      <ScenarioCompare org={org} ids={(ids ?? "").split(",").filter(Boolean)} />
    </AppShell>
  );
}
