import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { TemplateEditor } from "@/hrdocs/TemplateEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** HR letter templates (M-05-T08), `/o/:org/people/hr-documents`. */
export default async function HrDocumentsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="people/hr-documents">
      <TemplateEditor org={org} />
    </AppShell>
  );
}
