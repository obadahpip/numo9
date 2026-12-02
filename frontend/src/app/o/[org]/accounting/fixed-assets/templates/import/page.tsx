import { notFound } from "next/navigation";

import { TemplateImportScreen } from "@/assets/templates/TemplateImportScreen";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Depreciation template importer (I-04-T09), `/o/:org/accounting/fixed-assets/templates/import`. */
export default async function TemplateImportPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/fixed-assets">
      <TemplateImportScreen org={org} />
    </AppShell>
  );
}
