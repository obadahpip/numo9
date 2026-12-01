/**
 * The dashboard tile "Loan payments" (FN-03-T17, K-05 widget `loan_payments`, wireframe FN-03.3):
 * loan payments due this week (count and total) and overdue (count and total, in words as well as
 * red — never colour alone), the first few of each linking to the loan's Postings tab, and the
 * one-sentence 0 state.
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import { wm } from "./widgetMessages";

type Fm = ReturnType<typeof useFormatMessage>;

export interface LoanPaymentItem {
  loan: { id: string; label: string };
  n: number;
  date: string;
  payment: string;
  href: string;
}

interface Group {
  count: number;
  amount: string;
  items: LoanPaymentItem[];
}

export interface LoanPaymentsData {
  due_this_week?: Group;
  overdue?: Group;
  href?: string;
}

const EMPTY: Group = { count: 0, amount: "0.00", items: [] };

export function LoanPaymentsBody({
  data,
  locale,
  fm,
}: {
  data: LoanPaymentsData;
  locale: AppLocale;
  fm: Fm;
}) {
  const due = data.due_this_week ?? EMPTY;
  const overdue = data.overdue ?? EMPTY;
  const money = (value: string) => formatMoney(value, { locale });
  const item = (row: LoanPaymentItem) => (
    <li key={`${row.loan.id}-${row.n}`}>
      <Link href={row.href} className="hover:underline">
        {fm(wm.item, {
          loan: row.loan.label,
          n: row.n,
          date: formatDate(row.date, { locale }),
          amount: money(row.payment),
        })}
      </Link>
    </li>
  );
  if (due.count === 0 && overdue.count === 0) {
    return (
      <p className="text-sm text-fg-muted" data-widget-empty="">
        {fm(wm.empty)}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-3 text-sm">
      <div data-testid="loan-due-week">
        <p className="text-base font-semibold tabular-nums">
          {fm(wm.dueWeek, { count: due.count, amount: money(due.amount) })}
        </p>
        {due.items.length ? (
          <ul aria-label={fm(wm.dueList)} className="flex flex-col gap-1 text-fg-muted">
            {due.items.map(item)}
          </ul>
        ) : null}
      </div>
      <div data-testid="loan-overdue" className={overdue.count ? "text-fg-danger" : undefined}>
        <p className="text-base font-semibold tabular-nums">
          {fm(wm.overdue, { count: overdue.count, amount: money(overdue.amount) })}
        </p>
        {overdue.items.length ? (
          <ul aria-label={fm(wm.overdueList)} className="flex flex-col gap-1">
            {overdue.items.map(item)}
          </ul>
        ) : null}
      </div>
      {data.href ? (
        <Link href={data.href} className="text-fg-accent underline">
          {fm(wm.openLoans)}
        </Link>
      ) : null}
    </div>
  );
}
