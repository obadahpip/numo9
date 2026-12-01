import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { StockDocumentEditor } from "@/inventory/StockDocumentEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** One adjustment or transfer (H-04-T15), `/o/:org/inventory/adjustments/:id`. */
export default async function Page({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/adjustments">
      <StockDocumentEditor org={org} kind="adjustments" id={id} />
    </AppShell>
  );
}
