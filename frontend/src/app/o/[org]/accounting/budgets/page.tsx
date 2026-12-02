import { notFound } from "next/navigation";

import { BudgetList } from "@/budgets/BudgetList";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Budgets (K-04-T06), `/o/:org/accounting/budgets`. */
export default async function BudgetsPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/budgets">
      <BudgetList org={org} />
    </AppShell>
  );
}
