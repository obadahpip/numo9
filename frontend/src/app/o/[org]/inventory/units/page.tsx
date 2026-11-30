import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { UnitsScreen } from "@/items/UnitsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Units of measure (H-02-T11), `/o/:org/inventory/units`. */
export default async function UnitsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/units">
      <UnitsScreen org={org} />
    </AppShell>
  );
}
