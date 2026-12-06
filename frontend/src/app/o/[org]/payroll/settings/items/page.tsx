import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { PayItemTypesGrid } from "@/payroll/items/PayItemTypesGrid";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Earnings, deductions & benefits types (N-03-T13), `/o/:org/payroll/settings/items`. */
export default async function PayItemTypesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/settings">
      <div className="p-6">
        <PayItemTypesGrid org={org} />
      </div>
    </AppShell>
  );
}
