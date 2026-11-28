import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";
import { CreditNoteScreen } from "@/sales/credit-notes/CreditNoteScreen";

interface Params {
  org: string;
}

/** New credit note, `/o/:org/sales/credit-notes/new` (D-06-T09). */
export default async function NewCreditNotePage({ params }: { params: Promise<Params> }) {
  const { org } = await params;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org}>
      <CreditNoteScreen org={org} />
    </AppShell>
  );
}
