import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { DocumentTemplatePreview } from "@/documents/preview/DocumentTemplatePreview";
import { ORG_SLUG } from "@/routing/routes";
import { SettingsLayout } from "@/settings/SettingsLayout";

interface Params {
  org: string;
}

/** Settings → Document templates (X-02-T45), `/o/:org/settings/document-templates`. */
export default async function DocumentTemplatesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="settings/document-templates">
      <SettingsLayout org={org} section="settings/document-templates">
        <DocumentTemplatePreview org={org} />
      </SettingsLayout>
    </AppShell>
  );
}
