import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { StockTakeList } from "@/inventory/StockTakeScreens";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Stock takes (H-07-T14), `/o/:org/inventory/stock-takes`. */
export default async function StockTakesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/stock-takes">
      <StockTakeList org={org} />
    </AppShell>
  );
}
