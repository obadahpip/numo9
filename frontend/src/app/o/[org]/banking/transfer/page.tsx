import { BankingHome } from "@/banking/BankingHome";
import { notFound } from "next/navigation";

import { TransferScreen } from "@/banking/TransferScreen";
import type { TransferInitial } from "@/banking/TransferDialog";
import { AppShell } from "@/components/AppShell";
import { ORG_SLUG } from "@/routing/routes";

interface Params {
  org: string;
}

interface Search {
  from?: string;
  to?: string;
  amount?: string;
  date?: string;
  preset?: string;
}

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const DAY = /^\d{4}-\d{2}-\d{2}$/;
const AMOUNT = /^\d{1,15}(\.\d{1,2})?$/;
const PRESETS = ["fund_petty_cash", "pay_credit_card"] as const;

function initialOf(search: Search): TransferInitial {
  const preset = PRESETS.find((key) => key === search.preset) ?? null;
  return {
    from: search.from && UUID.test(search.from) ? search.from : null,
    to: search.to && UUID.test(search.to) ? search.to : null,
    amount: search.amount && AMOUNT.test(search.amount) ? search.amount : "",
    date: search.date && DAY.test(search.date) ? search.date : "",
    preset,
  };
}

/** Transfer money (F-06-T07), `/o/:org/banking/transfer?from=&to=&amount=&date=&preset=`. */
export default async function TransferPage({
  params,
  searchParams,
}: {
  params: Promise<Params>;
  searchParams: Promise<Search>;
}) {
  const { org } = await params;
  const search = await searchParams;
  if (!ORG_SLUG.test(org)) notFound();
  return (
    <AppShell org={org} modulePath="banking">
      {/* The dialog opens over the Bank accounts page (closing it leaves you there), never
          over a blank page. */}
      <BankingHome org={org} />
      <TransferScreen org={org} initial={initialOf(search)} />
    </AppShell>
  );
}
