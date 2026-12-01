import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LocationsScreen } from "@/inventory/LocationsScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Stock locations (H-03-T09), `/o/:org/inventory/locations`. */
export default async function LocationsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/locations">
      <LocationsScreen org={org} />
    </AppShell>
  );
}
