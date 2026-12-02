import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemBomScreen } from "@/inventory/ItemBomScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** An item's Bill of materials tab (H-08-T08), `/o/:org/inventory/items/:id/bom`. */
export default async function ItemBomPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemBomScreen org={org} id={id} />
    </AppShell>
  );
}
