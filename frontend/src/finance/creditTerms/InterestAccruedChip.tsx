"use client";

/**
 * The invoice's "interest accrued" chip (FN-04-T14): on a posted invoice past its due date, the
 * late interest accrued and not yet charged (`/finance/invoices/<id>/interest-accrued`), with the
 * days, the overdue balance and the rate; the next interest run charges it. Nothing when nothing
 * has accrued (paid, within grace, disputed, opted out, no rate) or without the Finance product.
 */
import { Badge, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { bannerApi, type InterestAccrued } from "./bannerApi";
import { bm } from "./bannerMessages";

const POSTED = new Set(["approved", "sent", "partially_paid"]);

export function InterestAccruedChip({
  org,
  invoice,
}: Readonly<{
  org: string;
  invoice: { id: string; status: string; due_date: string | null };
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<InterestAccrued | null>(null);
  const today = new Date().toISOString().slice(0, 10);
  const overdue = POSTED.has(invoice.status) && !!invoice.due_date && invoice.due_date < today;

  useEffect(() => {
    if (!overdue) return;
    let live = true;
    void bannerApi.interestAccrued(org, invoice.id).then((r) => {
      if (live && r.status === 200 && typeof r.body?.accrued === "string") setData(r.body);
    });
    return () => {
      live = false;
    };
  }, [org, invoice.id, overdue]);

  if (!overdue || !data || !(Number(data.accrued) > 0)) return null;
  const amount = formatMoney(data.accrued, { locale, currency: data.currency });
  return (
    <p className="flex flex-wrap items-center gap-2 text-sm text-fg" data-interest-accrued="">
      <Badge tone="warning">{fm(bm.interestChip, { amount })}</Badge>
      {data.calculation && data.terms ? (
        <span className="text-fg-muted">
          {fm(bm.interestDetail, {
            days: data.calculation.days,
            balance: formatMoney(data.calculation.balance, { locale, currency: data.currency }),
            rate: Number(data.terms.rate_pct),
            period: data.terms.period,
          })}
        </span>
      ) : null}
    </p>
  );
}
