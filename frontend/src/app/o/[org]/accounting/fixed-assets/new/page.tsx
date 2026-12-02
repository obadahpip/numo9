import { notFound } from "next/navigation";

import { AssetFormScreen } from "@/assets/AssetFormScreen";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * New fixed asset (I-01-T17), `/o/:org/accounting/fixed-assets/new` — `?document=<id>` creates
 * it from the inbox document (I-01-T12), which is attached on save.
 */
export default async function NewAssetPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ document?: string }>;
}) {
  const { org } = await params;
  const { document } = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <AssetFormScreen org={org} documentId={document && ID.test(document) ? document : null} />
    </AppShell>
  );
}
