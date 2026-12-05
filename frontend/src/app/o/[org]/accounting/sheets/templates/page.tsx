import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { TemplateGallery } from "@/sheets/TemplateGallery";

interface Params {
  org: string;
}

/** Sheets → templates (L-03-T08), `/o/:org/accounting/sheets/templates`: the gallery. */
export default async function SheetTemplatesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/sheets">
      <TemplateGallery org={org} />
    </AppShell>
  );
}
