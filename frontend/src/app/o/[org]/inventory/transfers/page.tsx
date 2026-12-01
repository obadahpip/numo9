import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { StockDocumentList } from "@/inventory/StockDocumentEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Stock transfers (H-04-T15), `/o/:org/inventory/transfers`. */
export default async function Page({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/transfers">
      <StockDocumentList org={org} kind="transfers" />
    </AppShell>
  );
}
