import { notFound } from "next/navigation";

import { AssetFormScreen } from "@/assets/AssetFormScreen";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A fixed asset (I-01-T17), `/o/:org/accounting/fixed-assets/:id`: the form and its schedule. */
export default async function AssetPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <AssetFormScreen org={org} id={id} />
    </AppShell>
  );
}
