import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { MovementList } from "@/inventory/MovementList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Stock movements (H-04-T16), `/o/:org/inventory/movements?source_type=&source_id=&journal=`. */
export default async function MovementsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/movements">
      <Suspense>
        <MovementList org={org} />
      </Suspense>
    </AppShell>
  );
}
