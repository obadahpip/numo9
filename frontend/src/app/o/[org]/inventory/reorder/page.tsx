import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ReorderSuggestions } from "@/inventory/ReorderSuggestions";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Reorder suggestions (H-07-T13), `/o/:org/inventory/reorder`. */
export default async function ReorderPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="inventory/reorder">
      <ReorderSuggestions org={org} />
    </AppShell>
  );
}
