"use client";

/**
 * The invoice's payment panel (D-05-T10), under the totals of a posted invoice that still owes
 * money: what is owed and **Record payment**, which opens Receive payment prefilled with the
 * customer, the amount and the allocation to this invoice. When the customer has unused credit, a
 * notice says so and links to the customer credits, where it can be applied to this invoice.
 */
import { formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useState } from "react";

import { useFormatMessage } from "@/i18n";

import type { Invoice } from "../invoices/api";
import { cents } from "./allocation";
import { customerCreditsUrl, paymentsApi, receivePaymentUrl } from "./api";
import { pm } from "./messages";

const PAYABLE = new Set(["approved", "sent", "partially_paid"]);

export function InvoicePaymentPanel({
  org,
  invoice,
}: Readonly<{ org: string; invoice: Invoice | null }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [credit, setCredit] = useState("0.00");
  const payable = Boolean(invoice && PAYABLE.has(invoice.status) && cents(invoice.amount_due) > 0);
  const customer = invoice?.customer.id ?? "";

  useEffect(() => {
    if (!payable || !customer) return;
    let current = true;
    void paymentsApi
      .openInvoices(org, customer)
      .then((r) => {
        if (current && r.status === 200) setCredit(r.body.credit_available);
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [org, customer, payable]);

  if (!invoice || !payable) return null;
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-2 rounded-md border border-border p-3"
      data-invoice-payment=""
    >
      <h2 id={`${ids}-title`} className="sr-only">
        {fm(pm.invoicePanel)}
      </h2>
      <p className="text-sm text-fg tabular-nums">
        {fm(pm.invoiceOwes, { amount: formatMoney(invoice.amount_due, { locale }) })}
      </p>
      <Link
        href={receivePaymentUrl(org, invoice.id)}
        className="n9-press self-start rounded-[0.8125rem] border border-border px-3 py-2 text-sm font-semibold text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
      >
        {fm(pm.recordPayment)}
      </Link>
      {cents(credit) > 0 ? (
        <p className="flex flex-wrap gap-x-2 text-sm text-fg" data-available-credit="">
          <span>
            {fm(pm.availableCreditInvoice, {
              customer: invoice.customer.name,
              amount: formatMoney(credit, { locale }),
            })}
          </span>
          <Link href={customerCreditsUrl(org, customer)} className="text-fg-link underline">
            {fm(pm.applyCredit)}
          </Link>
        </p>
      ) : null}
    </section>
  );
}
