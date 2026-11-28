import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { ChequeRegisterScreen } from "@/purchases/payments/ChequeRegisterScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Purchases → Cheque register (E-06-T14), `/o/:org/purchases/cheques`. */
export default async function ChequesPage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <Suspense>
        <ChequeRegisterScreen org={org} />
      </Suspense>
    </AppShell>
  );
}
