import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemEditor } from "@/items/ItemEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** An item (H-01-T17), `/o/:org/inventory/items/:id`. */
export default async function ItemPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemEditor org={org} id={id} />
    </AppShell>
  );
}
