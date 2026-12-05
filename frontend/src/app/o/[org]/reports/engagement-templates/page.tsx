import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TemplateEditor } from "@/reports/packs/templates/TemplateEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Reports → Engagement templates (K-06-T10), `/o/:org/reports/engagement-templates`. */
export default async function EngagementTemplatesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="reports">
      <TemplateEditor org={org} />
    </AppShell>
  );
}
