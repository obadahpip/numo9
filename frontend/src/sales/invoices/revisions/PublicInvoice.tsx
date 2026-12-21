"use client";

/**
 * The public invoice page (D-03b-T23), `/i/<token>` — where an invoice email's "View invoice"
 * link lands once the invoice has been revised: the link always resolves to the **current**
 * revision, so the page says "This invoice was revised" (the link was for 101, the invoice is
 * now 101-1, since when), shows the current figures and opens the current PDF. No sign-in: the
 * signed token is the credential.
 */
import { Button, ErrorState, Skeleton, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useState } from "react";

import { apiRequest, type ApiResult } from "@/auth/client";
import { useFormatMessage } from "@/i18n";

import { pim } from "./publicMessages";

export interface PublicInvoiceData {
  organisation: string;
  customer: string;
  number: string;
  sent_number: string;
  revised: boolean;
  revised_on: string | null;
  revision: number;
  date: string;
  due_date: string | null;
  currency: string;
  total: string;
  amount_due: string;
  pdf: string;
}

const pub = (token: string) => `/api/v1/invoice-view/${encodeURIComponent(token)}`;

export const publicInvoiceApi = {
  get: (token: string): Promise<ApiResult<PublicInvoiceData>> =>
    apiRequest(`${pub(token)}/current`),
};

export function PublicInvoice({ token }: Readonly<{ token: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [invoice, setInvoice] = useState<PublicInvoiceData | null>(null);
  const [gone, setGone] = useState<"missing" | "failed" | null>(null);

  useEffect(() => {
    void publicInvoiceApi.get(token).then((result) => {
      if (result.status === 200 && result.body.number) setInvoice(result.body);
      else setGone(result.status === 404 ? "missing" : "failed");
    });
  }, [token]);

  if (gone === "failed") {
    return (
      <ErrorState
        title={fm(pim.loadFailed)}
        retryLabel={fm(pim.retry)}
        onRetry={() => window.location.reload()}
      />
    );
  }
  if (gone) {
    return (
      <div className="flex flex-col gap-2" data-public-gone={gone}>
        <h1 className="text-xl font-semibold text-fg">{fm(pim.missing)}</h1>
        <p className="text-sm text-fg">{fm(pim.askAgain)}</p>
      </div>
    );
  }
  if (!invoice) return <Skeleton className="h-64" />;

  const money = (value: string) => formatMoney(value, { locale, currency: invoice.currency });
  const day = (value: string) => formatDate(value, { locale });
  return (
    <article
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-5"
      data-public-invoice={invoice.revised ? "revised" : "current"}
    >
      {invoice.revised ? (
        <section
          role="status"
          aria-labelledby={`${ids}-revised`}
          className="flex flex-col gap-1 rounded-md border border-border-accent bg-surface-accent-subtle p-4 text-sm text-fg"
        >
          <h2 id={`${ids}-revised`} className="text-base font-semibold">
            {fm(pim.revisedTitle)}
          </h2>
          <p>
            {fm(pim.revisedBody, {
              sent: invoice.sent_number,
              number: invoice.number,
              date: day(invoice.revised_on ?? invoice.date),
            })}
          </p>
        </section>
      ) : null}
      <header className="flex flex-col gap-1">
        <p className="text-sm text-fg-muted">{invoice.organisation}</p>
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(pim.title, { number: invoice.number })}
        </h1>
        <p className="text-sm text-fg">
          {fm(pim.forCustomer, { customer: invoice.customer, date: day(invoice.date) })}
        </p>
        {invoice.due_date ? (
          <p className="text-sm text-fg">{fm(pim.due, { date: day(invoice.due_date) })}</p>
        ) : null}
      </header>
      <div className="flex flex-col gap-1 text-base tabular-nums">
        <p>{fm(pim.total, { amount: money(invoice.total) })}</p>
        <p className="font-semibold">{fm(pim.amountDue, { amount: money(invoice.amount_due) })}</p>
      </div>
      <Button asChild variant="primary" className="w-fit">
        <a href={invoice.pdf} target="_blank" rel="noreferrer">
          {fm(pim.viewPdf, { number: invoice.number })}
        </a>
      </Button>
    </article>
  );
}
