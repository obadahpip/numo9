"use client";

/**
 * "Pay … by … to save …" (E-07-T09): the early-payment discount a bill or an invoice still offers
 * (the API's `discount_available`, `discount_until`, `discount_pay`, E-07-T08), with a countdown
 * chip — "2 days left", "Last day" (E-07-T10). Nothing when the document offers no discount now.
 */
import { Badge, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";

import { useFormatMessage } from "@/i18n";

import { dm } from "./messages";

export interface DiscountFields {
  discount_available?: string | null;
  discount_until?: string | null;
  discount_days_left?: number | null;
  discount_pay?: string | null;
}

export function DiscountCountdown({ days }: Readonly<{ days: number }>) {
  const fm = useFormatMessage();
  return (
    <Badge tone={days <= 2 ? "warning" : "info"} data-discount-countdown="">
      {fm(dm.discountDaysLeft, { days })}
    </Badge>
  );
}

export function EarlyDiscountNotice({
  document,
  side,
}: Readonly<{ document: DiscountFields; side: "sales" | "purchase" }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  if (!document.discount_available || !document.discount_until || !document.discount_pay)
    return null;
  return (
    <p
      role="note"
      data-early-discount=""
      className="flex flex-wrap items-center gap-2 rounded-md bg-surface-success-subtle p-3 text-sm text-fg"
    >
      <span>
        {fm(side === "sales" ? dm.discountOfferSales : dm.discountOfferPurchase, {
          pay: formatMoney(document.discount_pay, { locale }),
          date: formatDate(document.discount_until, { locale }),
          amount: formatMoney(document.discount_available, { locale }),
        })}
      </span>
      {document.discount_days_left !== null && document.discount_days_left !== undefined ? (
        <DiscountCountdown days={document.discount_days_left} />
      ) : null}
    </p>
  );
}
