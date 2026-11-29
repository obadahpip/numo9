import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { StatementRunWizard } from "@/sales/statements/StatementRunWizard";

interface Params {
  org: string;
}

/** Sales → Send statements (D-07-T12), `/o/:org/sales/statement-runs`: the bulk run wizard. */
export default async function StatementRunsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <StatementRunWizard org={org} />
    </AppShell>
  );
}
