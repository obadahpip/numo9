"use client";

/**
 * One service in the portal (P-03-T09, wireframe p03-621): what's included, the quote for the
 * organisation's province (price, each tax line, total), the engagement-letter note, and
 * "Buy — $total", which snapshots the price and opens Stripe Checkout (the page the server
 * returns). When the price changed since the page loaded the server refuses with the new quote:
 * the banner shows it and "Continue at $new" buys at that total — never a silent change. Back
 * from Stripe without paying (`?checkout=cancelled`): "Checkout cancelled. Nothing was charged."
 */
import { Button, formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { buy, getService, shopHref, type Quote, type ShopServiceDetail } from "./api";
import { m } from "./messages";
import { BillsNoticePanel, CannotBuy, NotOnboarded, ShopRefused } from "./ShopGates";

export function QuoteTable({ quote }: Readonly<{ quote: Quote }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string) => formatMoney(value, { locale, currency: quote.currency });
  return (
    <dl className="grid grid-cols-[1fr_auto] gap-x-4 gap-y-1 text-sm" data-quote="">
      <dt className="text-fg-muted">{t(m.price)}</dt>
      <dd className="text-right tabular-nums">{money(quote.subtotal)}</dd>
      {quote.tax_lines.map((line) => (
        <div key={line.key} className="contents">
          <dt className="text-fg-muted">{t(m.taxLine, { name: line.name, rate: line.rate })}</dt>
          <dd className="text-right tabular-nums">{money(line.amount)}</dd>
        </div>
      ))}
      <dt className="font-bold">{t(m.total)}</dt>
      <dd className="text-right font-extrabold tabular-nums" data-testid="quote-total">
        {money(quote.total)}
      </dd>
    </dl>
  );
}

export interface ServiceDetailProps {
  org: string;
  service: string;
  cancelled?: boolean;
  /** Where to send the buyer (Stripe Checkout); a prop so tests can watch it. */
  go?: (url: string) => void;
}

export function ServiceDetail({
  org,
  service,
  cancelled = false,
  go,
}: Readonly<ServiceDetailProps>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [detail, setDetail] = useState<ShopServiceDetail | null>(null);
  const [status, setStatus] = useState(0);
  const [changed, setChanged] = useState<Quote | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    let live = true;
    void getService(org, service).then((answer) => {
      if (!live) return;
      setStatus(answer.status);
      if (answer.status === 200) setDetail(answer.body);
    });
    return () => {
      live = false;
    };
  }, [org, service]);

  async function purchase(total: string) {
    setBusy(true);
    setError("");
    const answer = await buy(org, service, total);
    if (answer.status === 200 && answer.body.checkout_url) {
      (go ?? ((url: string) => window.location.assign(url)))(answer.body.checkout_url);
      return;
    }
    setBusy(false);
    if (answer.body.code === "payments.shop.price_changed" && answer.body.quote) {
      setChanged(answer.body.quote);
      return;
    }
    setError(answer.body.detail ?? t(m.loadError));
  }

  if (status === 0) return <p role="status">{t(m.loading)}</p>;
  if (status === 403 || status === 402) return <ShopRefused status={status} />;
  if (!detail) return <p role="alert">{t(m.loadError)}</p>;
  const quote = changed ?? detail.quote;
  const total = formatMoney(quote.total, { locale, currency: quote.currency });
  const canBuy = detail.can_buy && detail.practice.onboarded;
  return (
    <div className="flex flex-col gap-5" data-portal-service="">
      <Link href={shopHref(org)} className="text-sm underline">
        {t(m.back)}
      </Link>
      {cancelled ? (
        <p role="status" className="rounded-md border border-border bg-surface-muted p-3 text-sm">
          {t(m.cancelled)}
        </p>
      ) : null}
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{detail.name}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{detail.practice.name}</p>
      </div>
      {detail.description ? <p>{detail.description}</p> : null}
      {detail.deliverables.length ? (
        <section aria-labelledby="included">
          <h2 id="included" className="font-bold">
            {t(m.included)}
          </h2>
          <ul className="list-inside list-disc text-sm">
            {detail.deliverables.map((item) => (
              <li key={item.key}>{item.label}</li>
            ))}
          </ul>
        </section>
      ) : null}
      {detail.letter_required ? (
        <section aria-labelledby="letter">
          <h2 id="letter" className="font-bold">
            {t(m.letterTitle)}
          </h2>
          <p className="text-sm">{t(m.letterBody, { practice: detail.practice.name })}</p>
        </section>
      ) : null}
      <div className="flex max-w-md flex-col gap-3 rounded-lg border border-border p-4">
        <QuoteTable quote={quote} />
        {changed ? (
          <div
            role="alert"
            className="rounded-md border border-warning bg-warning-subtle p-3 text-sm"
          >
            <p className="font-bold">{t(m.priceChangedTitle)}</p>
            <p>{t(m.priceChangedBody, { practice: detail.practice.name, total })}</p>
          </div>
        ) : null}
        {canBuy ? (
          <Button
            variant="primary"
            className="min-h-touch-target"
            disabled={busy}
            onClick={() => void purchase(quote.total)}
          >
            {busy ? t(m.buying) : changed ? t(m.continueAt, { total }) : t(m.buyFor, { total })}
          </Button>
        ) : null}
        {detail.practice.onboarded ? null : <NotOnboarded practice={detail.practice.name} />}
        {detail.practice.onboarded && !detail.can_buy ? <CannotBuy /> : null}
        <BillsNoticePanel org={org} notice={detail.bills} />
        <p className="text-xs text-fg-muted">{t(m.stripeNote)}</p>
        <p className="text-xs text-fg-muted">
          {t(m.engagementNote, { practice: detail.practice.name })}
        </p>
        <p role="alert" className="text-sm text-danger">
          {error}
        </p>
      </div>
    </div>
  );
}
