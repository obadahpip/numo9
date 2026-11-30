import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ItemEditor } from "@/items/ItemEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** A new item (H-01-T17), `/o/:org/inventory/items/new`; `?scan=1` opens the scanner. */
export default async function NewItemPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ scan?: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const { scan } = await searchParams;
  return (
    <AppShell org={org} modulePath="inventory/items">
      <ItemEditor org={org} scan={scan === "1"} />
    </AppShell>
  );
}
