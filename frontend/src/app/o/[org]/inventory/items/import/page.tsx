import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ImportItemsScreen } from "@/items/ImportItemsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Item import and export (H-01-T21), `/o/:org/inventory/items/import`. */
export default async function ItemImportPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ImportItemsScreen org={org} />
    </AppShell>
  );
}
