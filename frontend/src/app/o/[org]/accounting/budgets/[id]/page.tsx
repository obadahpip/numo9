import { notFound } from "next/navigation";

import { BudgetGrid } from "@/budgets/BudgetGrid";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A budget's grid (K-04-T06), `/o/:org/accounting/budgets/:id`. */
export default async function BudgetPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/budgets">
      <BudgetGrid org={org} id={id} />
    </AppShell>
  );
}
