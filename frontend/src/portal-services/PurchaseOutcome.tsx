"use client";

/**
 * The page Stripe Checkout returns to (P-03-T09, wireframe p03-622): the purchase as Numo9 has it
 * — paid (amount, practice, engagement link, the bill recorded), confirming (the webhook hasn't
 * arrived yet: the page asks again every few seconds, up to a minute), pending PAD, failed or
 * expired — each saying whether money moved and what to do next.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { getPurchase, serviceHref, shopHref, type Purchase } from "./api";
import { m } from "./messages";

const POLL_MS = 3000;
const POLLS = 20;

export function PurchaseOutcome({
  org,
  purchase,
  pollMs = POLL_MS,
}: Readonly<{ org: string; purchase: string; pollMs?: number }>) {
  const t = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [row, setRow] = useState<Purchase | null>(null);
  const [status, setStatus] = useState(0);

  useEffect(() => {
    let live = true;
    let polls = 0;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const load = () =>
      void getPurchase(org, purchase).then((answer) => {
        if (!live) return;
        setStatus(answer.status);
        if (answer.status !== 200) return;
        setRow(answer.body);
        if (answer.body.status === "open" && polls < POLLS) {
          polls += 1;
          timer = setTimeout(load, pollMs);
        }
      });
    load();
    return () => {
      live = false;
      if (timer) clearTimeout(timer);
    };
  }, [org, purchase, pollMs]);

  if (status === 0) return <p role="status">{t(m.loading)}</p>;
  if (!row) return <p role="alert">{t(m.notFound)}</p>;
  const total = formatMoney(row.total, { locale, currency: row.currency });
  const back = (
    <Link href={shopHref(org)} className="underline">
      {t(m.back)}
    </Link>
  );
  const again = (
    <Link href={serviceHref(org, row.service.id)} className="font-semibold underline">
      {t(m.tryAgain)}
    </Link>
  );
  let title = t(m.waitingTitle);
  let body: React.ReactNode = <p>{t(m.waitingBody)}</p>;
  let tone = "border-border bg-surface-muted";
  if (row.status === "fulfilled") {
    tone = "border-success bg-success-subtle";
    title = t(m.successTitle);
    body = (
      <>
        <p>{t(m.successBody, { total, practice: row.practice.name, service: row.service.name })}</p>
        {row.bill.outcome === "recorded" ? (
          <p>{t(m.billRecorded, { number: row.bill.number })}</p>
        ) : null}
        {row.engagement ? (
          <p className="font-semibold">{t(m.openEngagement, { number: row.engagement.number })}</p>
        ) : null}
      </>
    );
  } else if (row.status === "processing") {
    title = t(m.pendingTitle);
    body = <p>{t(m.pendingBody)}</p>;
  } else if (row.status === "failed") {
    tone = "border-danger bg-danger-subtle";
    title = t(m.failedTitle);
    body = (
      <>
        <p>{t(m.failedBody, { reason: row.failure_message })}</p>
        {again}
      </>
    );
  } else if (row.status === "expired") {
    title = t(m.expiredTitle);
    body = (
      <>
        <p>{t(m.expiredBody)}</p>
        {again}
      </>
    );
  } else if (row.checkout_url) {
    body = (
      <>
        <p>{t(m.waitingBody)}</p>
        <a className="underline" href={row.checkout_url}>
          {t(m.resumeCheckout)}
        </a>
      </>
    );
  }
  return (
    <div className="flex flex-col gap-4" data-purchase-outcome={row.status}>
      {back}
      <section
        aria-live="polite"
        className={`flex max-w-xl flex-col gap-2 rounded-lg border p-5 ${tone}`}
      >
        <h1 className="text-xl font-extrabold">{title}</h1>
        {body}
      </section>
    </div>
  );
}
