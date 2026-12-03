import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { AnalyticsSettingsCard } from "@/inventory/AnalyticsSettingsCard";
import { CostingSettingsCard } from "@/inventory/CostingSettingsCard";
import { InventorySettingsHeading } from "@/inventory/InventorySettingsHeading";
import { TrackingSettingsCard } from "@/inventory/TrackingSettingsCard";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Inventory settings with the costing card (H-05-T13), the batches and expiry card (H-06-T12)
 * and the analytics card (H-10-T09), `/o/:org/inventory/settings`. */
export default async function InventorySettingsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/settings">
      <div className="flex flex-col gap-6 p-6">
        <InventorySettingsHeading />
        <CostingSettingsCard org={org} />
        <TrackingSettingsCard org={org} />
        <AnalyticsSettingsCard org={org} />
      </div>
    </AppShell>
  );
}
