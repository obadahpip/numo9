import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { LoanDetail } from "@/finance/LoanDetail";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/**
 * A loan, `/o/:org/finance/loans/:id`: its terms, accounts and fees (FN-01-T14) and its
 * amortisation schedule (`?tab=schedule`, FN-02-T15).
 */
export default async function LoanPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="finance/loans">
      <Suspense>
        <LoanDetail org={org} id={id} />
      </Suspense>
    </AppShell>
  );
}
