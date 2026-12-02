import { notFound } from "next/navigation";

import { AssetImportScreen } from "@/assets/AssetImportScreen";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Fixed-asset import (I-01-T20), `/o/:org/accounting/fixed-assets/import`. */
export default async function AssetImportPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <AssetImportScreen org={org} />
    </AppShell>
  );
}
