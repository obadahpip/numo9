import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemList } from "@/items/ItemList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Items (H-01-T16), `/o/:org/inventory/items`; `?category=` opens a category's subtree. */
export default async function ItemsPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ category?: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const { category } = await searchParams;
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemList org={org} initialCategory={category && ID.test(category) ? category : null} />
    </AppShell>
  );
}
