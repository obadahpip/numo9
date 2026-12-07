/**
 * The dashboard tile "Taxes due" (G-09-T32, K-05 widget `taxes_due`): the Owing tab's count and
 * total (same rule server side), overdue in words, the first five obligations each opening its
 * review, refunds expected (never payable), the one-sentence 0 state and a link to Tax payments.
 */
import { formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import { wm } from "./widgetMessages";

type Fm = ReturnType<typeof useFormatMessage>;

export interface TaxesDueItem {
  id: string;
  label: string;
  kind: string;
  due_date: string;
  balance: string;
  overdue: boolean;
  href: string;
}

export interface TaxesDueData {
  count?: number;
  amount?: string;
  overdue?: { count: number; amount: string };
  items?: TaxesDueItem[];
  refunds_expected?: { count: number; amount: string };
  href?: string;
}

export function TaxesDueBody({
  data,
  locale,
  fm,
}: {
  data: TaxesDueData;
  locale: AppLocale;
  fm: Fm;
}) {
  const money = (value: string) => formatMoney(value, { locale });
  const count = data.count ?? 0;
  const refunds = data.refunds_expected ?? { count: 0, amount: "0.00" };
  if (count === 0 && refunds.count === 0) {
    return (
      <p className="text-sm text-fg-muted" data-widget-empty="">
        {fm(wm.empty)}
      </p>
    );
  }
  return (
    <div className="flex flex-col gap-2 text-sm">
      <p className="text-base font-semibold tabular-nums" data-testid="taxes-due-total">
        {fm(wm.total, { count, amount: money(data.amount ?? "0.00") })}
      </p>
      {data.overdue && data.overdue.count > 0 ? (
        <p className="font-semibold text-fg-danger">
          {fm(wm.overdue, { count: data.overdue.count, amount: money(data.overdue.amount) })}
        </p>
      ) : null}
      {data.items?.length ? (
        <ul aria-label={fm(wm.list)} className="flex flex-col gap-1 text-fg-muted">
          {data.items.map((item) => (
            <li key={item.id}>
              <Link href={item.href} className="hover:underline">
                {fm(wm.item, {
                  label: item.label,
                  amount: money(item.balance),
                  date: formatDate(item.due_date, { locale }),
                })}
              </Link>
            </li>
          ))}
        </ul>
      ) : null}
      {refunds.count > 0 ? (
        <p className="text-fg-muted">
          {fm(wm.refunds, { count: refunds.count, amount: money(refunds.amount) })}
        </p>
      ) : null}
      {data.href ? (
        <Link href={data.href} className="font-semibold underline">
          {fm(wm.open)}
        </Link>
      ) : null}
    </div>
  );
}
