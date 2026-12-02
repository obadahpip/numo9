import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemTrackingScreen } from "@/inventory/ItemTrackingScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** An item's Batches/Serials tab (H-06-T12), `/o/:org/inventory/items/:id/tracking`. */
export default async function ItemTrackingPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemTrackingScreen org={org} id={id} />
    </AppShell>
  );
}
