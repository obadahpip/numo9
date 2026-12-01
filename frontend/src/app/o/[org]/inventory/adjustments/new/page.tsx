import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { StockDocumentEditor } from "@/inventory/StockDocumentEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** A new draft (H-04-T15), `/o/:org/inventory/adjustments/new`. */
export default async function Page({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/adjustments">
      <StockDocumentEditor org={org} kind="adjustments" />
    </AppShell>
  );
}
