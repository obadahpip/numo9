import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LoanEditor } from "@/finance/LoanEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** A loan (FN-01-T14), `/o/:org/finance/loans/:id`: its terms, accounts and fees. */
export default async function LoanPage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="finance/loans">
      <LoanEditor org={org} id={id} />
    </AppShell>
  );
}
