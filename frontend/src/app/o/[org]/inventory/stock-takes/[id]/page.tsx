import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { StockTakeScreen } from "@/inventory/StockTakeScreens";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One stock take (H-07-T14): start, count (375 px first), review, approve. */
export default async function StockTakePage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/stock-takes">
      <StockTakeScreen org={org} id={id} />
    </AppShell>
  );
}
