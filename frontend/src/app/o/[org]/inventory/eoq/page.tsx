import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { EoqParametersGrid } from "@/inventory/EoqParametersGrid";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** EOQ parameters (H-11-T12), `/o/:org/inventory/eoq`. */
export default async function EoqPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/eoq">
      <EoqParametersGrid org={org} />
    </AppShell>
  );
}
