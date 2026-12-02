import { notFound } from "next/navigation";

import { TemplateVersions } from "@/assets/templates/TemplateVersions";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Depreciation template versions (I-04-T10), `/o/:org/accounting/fixed-assets/templates`. */
export default async function TemplateVersionsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <TemplateVersions org={org} />
    </AppShell>
  );
}
