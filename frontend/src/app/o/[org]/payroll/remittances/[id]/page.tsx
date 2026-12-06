import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { RemittanceDetailScreen } from "@/payroll/remittances/RemittanceDetailScreen";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
  id: string;
}

const ID = /^[0-9a-f-]{36}$/;

/** One remittance — PD7A-style summary, pay panel, record payment (N-07-T13). */
export default async function RemittancePage({ params }: { params: Promise<Params> }) {
  const { org, id } = await params;
  if (!ORG_SLUG.test(org) || !ID.test(id)) notFound();
  return (
    <AppShell org={org} modulePath="payroll/remittances">
      <RemittanceDetailScreen org={org} id={id} />
    </AppShell>
  );
}
