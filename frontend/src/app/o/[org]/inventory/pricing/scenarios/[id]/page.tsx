import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ScenarioEditorWithApply } from "@/inventory/ScenarioPage";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

/** Price scenario editor (H-12-T12) with its apply step (H-12-T13),
 * `/o/:org/inventory/pricing/scenarios/:id`. */
export default async function ScenarioPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ apply?: string }>;
}) {
  const { org, id } = await params;
  const { apply } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/pricing/scenarios">
      <ScenarioEditorWithApply org={org} id={id} apply={apply === "1"} />
    </AppShell>
  );
}
