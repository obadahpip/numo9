import { notFound } from "next/navigation";

import { AssetRegister } from "@/assets/AssetRegister";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** The fixed-asset register (I-01-T16), `/o/:org/accounting/fixed-assets`: no setup step. */
export default async function FixedAssetsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <AssetRegister org={org} />
    </AppShell>
  );
}
