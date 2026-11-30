import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { LoanEditor } from "@/finance/LoanEditor";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** New loan (FN-01-T14), `/o/:org/finance/loans/new`; `?existing=1` opens existing-loan mode. */
export default async function NewLoanPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<{ existing?: string }>;
}) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  const { existing } = await searchParams;
  return (
    <AppShell org={org} modulePath="finance/loans">
      <LoanEditor org={org} existing={existing === "1"} />
    </AppShell>
  );
}
