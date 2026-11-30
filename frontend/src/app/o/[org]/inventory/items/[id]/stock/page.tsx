import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemStockScreen } from "@/inventory/ItemStockScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** An item's stock card (H-03-T11, T12), `/o/:org/inventory/items/:id/stock?location=`. */
export default async function ItemStockPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { org, id } = await params;
  const { location } = await searchParams;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemStockScreen org={org} id={id} location={typeof location === "string" ? location : ""} />
    </AppShell>
  );
}
