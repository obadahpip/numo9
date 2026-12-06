import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { getFormatMessage } from "@/i18n/server";
import { isFilter } from "@/practicepayroll/api";
import { m } from "@/practicepayroll/messages";
import { PracticePayrollScreen } from "@/practicepayroll/PracticePayrollScreen";

interface Params {
  practice: string;
}

/** Practice public id (UUID). */
const PRACTICE_ID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

export async function generateMetadata() {
  const fm = await getFormatMessage();
  return { title: `${fm(m.title)} · Numo9` };
}

/** Practice payroll (N-10-T06), `/p/:practice/payroll`: organisations the member runs payroll
 * for, with the next pay, run, remittance due and a button into the organisation's wizard. */
export default async function PracticePayrollPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Record<string, string | string[] | undefined>>;
}) {
  const { practice } = await params;
  if (!PRACTICE_ID.test(practice)) notFound();
  const query = await searchParams;
  const filter = typeof query.filter === "string" && isFilter(query.filter) ? query.filter : "all";
  const scope = query.scope === "mine" || query.scope === "all" ? query.scope : undefined;
  const fm = await getFormatMessage();
  return (
    <AppShell practice={practice} section={fm(m.crumb)}>
      <PracticePayrollScreen practice={practice} initialFilter={filter} initialScope={scope} />
    </AppShell>
  );
}
