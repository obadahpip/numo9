import { notFound } from "next/navigation";

import { AppShell } from "@/components/AppShell";
import { JournalForm, type JournalPrefill } from "@/journals/write/JournalForm";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

/** Accounting → Journals → new manual journal (C-03-T11), `/o/:org/accounting/journals/new`;
 * `?copy=<journal>` starts from another journal's lines (Copy journal, C-04-T10);
 * `?date=&narration=&debit=<account>&credit=<account>&amount=` starts from a two-line entry (the
 * negative-balance panel's Shareholder-loan remedy, F-07-T06). */
const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const AMOUNT = /^\d{1,15}(\.\d{1,2})?$/;

interface Search {
  copy?: string;
  date?: string;
  narration?: string;
  debit?: string;
  credit?: string;
  amount?: string;
}

function prefillOf(search: Search): JournalPrefill | null {
  const { date, narration, debit, credit, amount } = search;
  const day = date && DAY.test(date) ? date : undefined;
  const lines =
    debit && credit && UUID.test(debit) && UUID.test(credit) && amount && AMOUNT.test(amount)
      ? [
          { account: debit, debit: amount },
          { account: credit, credit: amount },
        ]
      : undefined;
  if (!day && !lines && !narration) return null;
  return { date: day, narration: narration?.slice(0, 500), lines };
}

export default async function NewJournalPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Search>;
}) {
  const { org } = await params;
  const search = await searchParams;
  const { copy } = search;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="accounting/journals">
      <JournalForm
        org={org}
        copyOf={copy && UUID.test(copy) ? copy : null}
        prefill={prefillOf(search)}
      />
    </AppShell>
  );
}
