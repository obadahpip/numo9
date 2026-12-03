import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { MovementCover } from "@/inventory/MovementCover";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Movement & cover (H-10-T08), `/o/:org/inventory/analytics/movement`. */
export default async function MovementCoverPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/analytics/movement">
      <MovementCover org={org} />
    </AppShell>
  );
}
