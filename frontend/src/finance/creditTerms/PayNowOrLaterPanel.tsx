"use client";

/**
 * The bill's "pay now or later" banner (FN-04-T14, F5 flow, wireframe FN-04.2 markers 1–5): on an
 * approved, unpaid bill whose discount window is still open — pay by the discount date (amount and
 * saving) or on the due date (full amount and the days of credit gained), the cost of waiting a
 * year from the Formula Registry (`finance.cost_of_forgoing_discount`, FN-04-T05) with the formula
 * and whose version it is, and the two actions (a payment today, or one dated on the due date, in
 * the batch builder). After the window: "Discount captured" (E-07 posted it once) or "Discount
 * window closed — … missed". Without the Finance product (402) or the permission (403) the
 * `fallback` (E-07's discount notice) shows instead; no banner in the other cases.
 */
import { Badge, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { type ReactNode, useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { bannerApi, type CostOfForgoing } from "./bannerApi";
import { bm } from "./bannerMessages";

const STATES = new Set(["open", "captured", "missed", "none"]);
const day = (iso: string) => new Date(`${iso}T12:00:00`);

export function payUrl(org: string, search: string, date?: string | null): string {
  const query = new URLSearchParams();
  if (date) query.set("date", date);
  if (search) query.set("q", search);
  const text = query.toString();
  return `/o/${org}/purchases/payment-batches/new${text ? `?${text}` : ""}`;
}

export function PayNowOrLaterPanel({
  org,
  billId,
  search = "",
  fallback = null,
  refreshKey,
}: Readonly<{
  org: string;
  billId: string;
  /** What the batch builder searches for to find the bill (its number). */
  search?: string;
  fallback?: ReactNode;
  /** Changes when the bill changes (status, payments): the figures are fetched again. */
  refreshKey?: string;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [data, setData] = useState<CostOfForgoing | null>(null);
  const [unavailable, setUnavailable] = useState(false);

  useEffect(() => {
    let live = true;
    void bannerApi.costOfForgoing(org, billId).then((r) => {
      if (!live) return;
      if (r.status === 200 && STATES.has((r.body as Partial<CostOfForgoing> | null)?.state ?? "")) {
        setData(r.body);
        setUnavailable(false);
      } else {
        setData(null);
        setUnavailable(true);
      }
    });
    return () => {
      live = false;
    };
  }, [org, billId, refreshKey]);

  if (unavailable) return <>{fallback}</>;
  if (!data || data.state === "none") return null;
  const money = (value: string | null) =>
    value === null ? "" : formatMoney(value, { locale, currency: data.currency });

  if (data.state === "captured") {
    return (
      <div
        role="note"
        className="rounded-md bg-surface-success-subtle p-3 text-sm text-fg"
        data-pay-now-or-later="captured"
      >
        <p className="font-semibold">
          {fm(bm.captured, {
            amount: money(data.discount),
            date: day(data.captured_on ?? data.bill_date),
          })}
        </p>
        <p className="text-fg-muted">{fm(bm.capturedNote)}</p>
      </div>
    );
  }
  if (data.state === "missed") {
    return (
      <div
        role="note"
        className="rounded-md bg-surface-warning-subtle p-3 text-sm text-fg"
        data-pay-now-or-later="missed"
      >
        <p className="font-semibold">
          {fm(bm.missed, {
            amount: money(data.discount),
            date: day(data.discount_until ?? data.bill_date),
          })}
        </p>
        <p className="text-fg-muted">{fm(bm.missedNote, { amount: money(data.amount_due) })}</p>
      </div>
    );
  }

  const source = data.formula?.is_default
    ? fm(bm.defaultFormula)
    : fm(bm.clientFormula, { version: data.formula?.version ?? 0 });
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border bg-surface-info-subtle p-4 text-sm text-fg"
      data-pay-now-or-later="open"
    >
      <div className="flex flex-wrap items-center gap-2">
        <h2 id={`${ids}-title`} className="text-base font-semibold">
          {fm(bm.title)}
        </h2>
        {data.days_left !== null ? (
          <Badge tone={data.days_left <= 2 ? "warning" : "info"}>
            {fm(bm.daysLeft, { days: data.days_left })}
          </Badge>
        ) : null}
      </div>
      <p>
        {fm(bm.terms, {
          pct: Number(data.discount_pct),
          days: data.discount_days,
          net: data.net_days ?? 0,
        })}
      </p>
      <div className="grid gap-3 sm:grid-cols-2">
        <div className="rounded-md bg-surface p-3" data-choice="discount">
          <p className="font-semibold">{fm(bm.payBy, { date: day(data.discount_until!) })}</p>
          <p>
            {fm(bm.payByDetail, {
              amount: money(data.pay_now),
              saving: money(data.discount),
              pct: Number(data.discount_pct),
            })}
          </p>
        </div>
        <div className="rounded-md bg-surface p-3" data-choice="due">
          <p className="font-semibold">
            {data.due_date ? fm(bm.payLater, { date: day(data.due_date) }) : null}
          </p>
          <p>
            {fm(bm.payLaterDetail, {
              amount: money(data.pay_later),
              days: data.extra_days ?? 0,
            })}
          </p>
        </div>
      </div>
      {data.annual_cost_pct ? (
        <div data-cost-of-waiting="">
          <p className="font-semibold">{fm(bm.cost, { pct: Number(data.annual_cost_pct) })}</p>
          <p className="text-fg-muted">
            {fm(bm.formula, { net: data.net_days ?? 0, days: data.discount_days, source })}
          </p>
        </div>
      ) : null}
      <div className="flex flex-wrap gap-3">
        <Link
          href={payUrl(org, search)}
          className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] bg-surface-accent px-4 font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
        >
          {fm(bm.payNow, { amount: money(data.pay_now) })}
        </Link>
        {data.due_date ? (
          <Link
            href={payUrl(org, search, data.due_date)}
            className="n9-press inline-flex min-h-touch-target items-center rounded-[0.8125rem] border border-border px-4 font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
          >
            {fm(bm.schedule, { date: day(data.due_date) })}
          </Link>
        ) : null}
      </div>
    </section>
  );
}
