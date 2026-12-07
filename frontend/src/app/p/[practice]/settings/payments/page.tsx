import { notFound } from "next/navigation";
import { Suspense } from "react";

import { AppShell } from "@/components/AppShell";
import { PracticePaymentsScreen } from "@/payments/PracticePaymentsScreen";

interface Params {
  practice: string;
}

/** Practice public id (UUID). */
const PRACTICE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** Practice ▸ Settings ▸ Payouts (P-01-T17), `/p/:practice/settings/payments`: the practice's
 * own Stripe account for selling services to client organisations (P-03). */
export default async function PracticePaymentsPage({ params }: { params: Promise<Params> }) {
  const { practice } = await params;
  if (!PRACTICE_ID.test(practice)) notFound();
  return (
    <AppShell practice={practice}>
      <Suspense>
        <PracticePaymentsScreen practice={practice} />
      </Suspense>
    </AppShell>
  );
}
