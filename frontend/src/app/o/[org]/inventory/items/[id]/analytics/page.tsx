import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemAnalyticsScreen } from "@/inventory/ItemAnalyticsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** An item's Analytics tab (H-09-T10), `/o/:org/inventory/items/:id/analytics`. */
export default async function ItemAnalyticsPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemAnalyticsScreen org={org} id={id} />
    </AppShell>
  );
}
