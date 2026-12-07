/**
 * The dashboard tile "Disputes needing a response" (P-05-T09, K-05 widget `disputes`): how many,
 * the first five by deadline with the days left (countdown tone), each opening its dispute, and a
 * link to Refunds & disputes; the 0 state in one sentence.
 */
import { Badge, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";

import type { useFormatMessage } from "@/i18n";

import { countdownTone } from "./api";
import { m } from "./messages";

type Fm = ReturnType<typeof useFormatMessage>;

export interface DisputesTileData {
  count?: number;
  items?: {
    id: string;
    customer: string;
    invoice: string;
    amount: string;
    currency: string;
    due_date: string | null;
    days_left: number | null;
    href: string;
  }[];
  href?: string;
}

export function DisputesBody({
  data,
  locale,
  fm,
}: {
  data: DisputesTileData;
  locale: AppLocale;
  fm: Fm;
}) {
  const count = data.count ?? 0;
  return (
    <div className="flex flex-col gap-2 text-sm" data-disputes-tile="">
      <p className="font-semibold" data-testid="disputes-count">
        {count ? fm(m.tileCount, { count }) : fm(m.tileNone)}
      </p>
      {(data.items ?? []).map((item) => (
        <Link key={item.id} href={item.href} className="flex items-center justify-between gap-2">
          <span className="underline">
            {fm(m.tileItem, {
              customer: item.customer,
              amount: formatMoney(item.amount, { locale, currency: item.currency }),
            })}
          </span>
          {item.due_date && item.days_left !== null ? (
            <Badge tone={countdownTone(item.days_left)} dot>
              {fm(m.daysShort, { date: item.due_date, days: item.days_left })}
            </Badge>
          ) : null}
        </Link>
      ))}
      {data.href ? (
        <Link href={data.href} className="underline">
          {fm(m.tileOpen)}
        </Link>
      ) : null}
    </div>
  );
}
