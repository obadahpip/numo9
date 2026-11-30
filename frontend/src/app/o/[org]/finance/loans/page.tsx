import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LoanList } from "@/finance/LoanList";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Loans (FN-01-T13), `/o/:org/finance/loans`. */
export default async function LoansPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="finance/loans">
      <LoanList org={org} />
    </AppShell>
  );
}
