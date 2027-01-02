"use client";

import { Badge, Button, formatMoney, SkeletonText, type BadgeTone } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import type { AppLocale } from "@/i18n/locales";
import { defineMessages, useFormatMessage } from "@/i18n";

import {
  confirmCheck,
  createIntent,
  getPaymentStatus,
  getPayPage,
  receiptUrl,
  type PayPageData,
  type PayScope,
  type PaymentStatus,
} from "./api";
import { mountPaymentElement, type MountedPayment } from "./stripeClient";

const m = defineMessages({
  amountDue: {
    id: "payments.pay.amountDue",
    defaultMessage: "Amount due",
    description: "Label above the amount",
  },
  paidSoFar: {
    id: "payments.pay.paidSoFar",
    defaultMessage: "{currency} · paid so far {paid}",
    description: "Under the amount",
  },
  invoiceDue: {
    id: "payments.pay.invoiceDue",
    defaultMessage: "Invoice {number} · due {date}",
    description: "Header line",
  },
  invoiceOnly: {
    id: "payments.pay.invoiceOnly",
    defaultMessage: "Invoice {number}",
    description: "Header line without due date",
  },
  statementHeader: {
    id: "payments.pay.statementHeader",
    defaultMessage:
      "Statement for {customer} · {count, plural, one {# open invoice} other {# open invoices}}, oldest due first",
    description: "Header line of a statement pay page (D-08-T07)",
  },
  statementSummary: {
    id: "payments.pay.statementSummary",
    defaultMessage: "Open invoices · {count, plural, one {# invoice} other {# invoices}}",
    description: "Collapsible heading of a statement pay page",
  },
  superseded: {
    id: "payments.pay.superseded",
    defaultMessage:
      "This invoice was updated to {to} on {date}. You're paying the current version — the amount below is what's owed now.",
    description: "Banner: the link was for an earlier revision",
  },
  changed: {
    id: "payments.pay.changed",
    defaultMessage:
      "This invoice changed while you were paying. Nothing was charged — the amount below is what's owed now.",
    description: "Banner after a revision during checkout",
  },
  summaryLine: {
    id: "payments.pay.summaryLine",
    defaultMessage: "Invoice summary · {count, plural, one {# item} other {# items}}",
    description: "Collapsible heading with the items count",
  },
  item: { id: "payments.pay.item", defaultMessage: "Item", description: "Column" },
  qty: { id: "payments.pay.qty", defaultMessage: "Qty", description: "Column" },
  rate: { id: "payments.pay.rate", defaultMessage: "Rate", description: "Column" },
  amount: { id: "payments.pay.amount", defaultMessage: "Amount", description: "Column" },
  subtotal: { id: "payments.pay.subtotal", defaultMessage: "Subtotal", description: "Total row" },
  total: { id: "payments.pay.total", defaultMessage: "Total", description: "Total row" },
  paid: { id: "payments.pay.paid", defaultMessage: "Paid", description: "Total row" },
  payButton: {
    id: "payments.pay.payButton",
    defaultMessage: "Pay {amount}",
    description: "The primary button",
  },
  trust: {
    id: "payments.pay.trust",
    defaultMessage:
      "Payments are processed securely by Stripe. Numo9 never sees your card or bank details.",
    description: "Trust note",
  },
  stateReady: {
    id: "payments.pay.state.ready",
    defaultMessage: "Ready to pay.",
    description: "Live status",
  },
  stateWorking: {
    id: "payments.pay.state.working",
    defaultMessage: "Processing your payment…",
    description: "Live status",
  },
  statePaid: {
    id: "payments.pay.state.paid",
    defaultMessage: "Paid in full. Thank you — nothing is owing.",
    description: "Paid state",
  },
  stateVoid: {
    id: "payments.pay.state.void",
    defaultMessage: "This invoice was cancelled. Nothing is owing.",
    description: "Void state",
  },
  stateExpired: {
    id: "payments.pay.state.expired",
    defaultMessage: "This payment link has expired. Ask {org} for a new link.",
    description: "Expired / revoked state",
  },
  stateUnavailable: {
    id: "payments.pay.state.unavailable",
    defaultMessage:
      "Online payment isn't available right now. Nothing was charged. Try again later, or pay another way as the invoice says.",
    description: "Gateway down / account restricted",
  },
  statePending: {
    id: "payments.pay.state.pending",
    defaultMessage:
      "Your bank payment of {amount} is processing. Pre-authorized debits take 3–5 business days; we'll email your receipt when it clears.",
    description: "PAD processing",
  },
  stateFailed: {
    id: "payments.pay.state.failed",
    defaultMessage: "The payment didn't go through: {reason}",
    description: "Error",
  },
  chipPaid: { id: "payments.pay.chip.paid", defaultMessage: "Paid", description: "Chip" },
  chipPartial: {
    id: "payments.pay.chip.partial",
    defaultMessage: "Partially paid",
    description: "Chip",
  },
  chipVoid: { id: "payments.pay.chip.void", defaultMessage: "Voided", description: "Chip" },
  chipExpired: {
    id: "payments.pay.chip.expired",
    defaultMessage: "Link expired",
    description: "Chip",
  },
  chipPending: {
    id: "payments.pay.chip.pending",
    defaultMessage: "Payment pending",
    description: "Chip",
  },
  chipUnavailable: {
    id: "payments.pay.chip.unavailable",
    defaultMessage: "Online payment unavailable",
    description: "Chip",
  },
  retry: { id: "payments.pay.retry", defaultMessage: "Try again", description: "Button" },
  notFound: {
    id: "payments.pay.notFound",
    defaultMessage: "This payment link isn't valid.",
    description: "404 state",
  },
  receiptTitle: {
    id: "payments.pay.receiptTitle",
    defaultMessage: "Payment received",
    description: "Receipt heading",
  },
  receiptLine: {
    id: "payments.pay.receiptLine",
    defaultMessage: "{amount} · {method}",
    description: "Receipt summary",
  },
  receiptNumber: {
    id: "payments.pay.receiptNumber",
    defaultMessage: "Receipt no.",
    description: "Receipt row",
  },
  remaining: {
    id: "payments.pay.remaining",
    defaultMessage: "Remaining",
    description: "Receipt row",
  },
  paidTo: { id: "payments.pay.paidTo", defaultMessage: "Paid to", description: "Receipt row" },
  invoiceRow: {
    id: "payments.pay.invoiceRow",
    defaultMessage: "Invoice",
    description: "Receipt row",
  },
  download: {
    id: "payments.pay.download",
    defaultMessage: "Download receipt (PDF)",
    description: "Receipt link",
  },
  receiptPreparing: {
    id: "payments.pay.receiptPreparing",
    defaultMessage: "Your receipt is being prepared…",
    description: "Before the PDF exists",
  },
  emailed: {
    id: "payments.pay.emailed",
    defaultMessage: "A copy was emailed to you.",
    description: "Receipt note",
  },
  loading: {
    id: "payments.pay.loading",
    defaultMessage: "Loading the invoice…",
    description: "Loading",
  },
});

const POLL_MS = 2_000;

export function PayPage({
  token,
  revision,
  updated,
  scope = "invoice",
}: Readonly<{ token: string; revision?: string; updated?: boolean; scope?: PayScope }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string, currency = "CAD") =>
    formatMoney(value, { locale }) + (currency === "CAD" ? "" : ` ${currency}`);
  const [page, setPage] = useState<PayPageData | null>(null);
  const [missing, setMissing] = useState(false);
  const [changed, setChanged] = useState(false);
  const [payment, setPayment] = useState("");
  const [status, setStatus] = useState<PaymentStatus | null>(null);
  const [busy, setBusy] = useState(false);
  const [live, setLive] = useState("");
  const [error, setError] = useState("");
  const [mountFailed, setMountFailed] = useState(false);
  const holder = useRef<HTMLDivElement>(null);
  const mounted = useRef<MountedPayment | null>(null);

  const load = useCallback(async () => {
    const result = await getPayPage(token, revision, scope);
    if (result.status === 404) setMissing(true);
    else if (result.status === 200) setPage(result.body);
    else setMissing(true);
  }, [revision, scope, token]);

  useEffect(() => {
    void load();
  }, [load]);

  const payable =
    page?.state === "payable" && page.payment?.available === true && page.invoice !== null;

  // Create (or reuse) the intent and mount Stripe's Payment Element.
  useEffect(() => {
    if (!payable || !page?.payment || !holder.current || payment) return;
    let cancelled = false;
    void (async () => {
      const intent = await createIntent(token, undefined, scope);
      if (cancelled || intent.status !== 200) {
        if (intent.status !== 200) setError(intent.body.detail ?? "");
        return;
      }
      setPayment(intent.body.payment);
      try {
        mounted.current = await mountPaymentElement(holder.current as HTMLElement, {
          publishableKey: page.payment!.publishable_key,
          stripeAccount: page.payment!.stripe_account,
          clientSecret: intent.body.client_secret,
          locale,
        });
        setLive(fm(m.stateReady));
      } catch {
        setMountFailed(true);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [fm, locale, page, payable, payment, scope, token]);

  // Poll the payment's status after confirming until it settles (receipt, pending, failed).
  useEffect(() => {
    if (!payment || !status || (status.status === "succeeded" && status.receipt_available)) return;
    if (status.status === "failed" || status.status === "canceled") return;
    const timer = window.setTimeout(async () => {
      const next = await getPaymentStatus(token, payment, scope);
      if (next.status === 200) setStatus(next.body);
    }, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [payment, scope, status, token]);

  const pay = async () => {
    if (!mounted.current || busy) return;
    setBusy(true);
    setError("");
    setLive(fm(m.stateWorking));
    const check = await confirmCheck(token, payment, scope);
    if (check.status === 409) {
      mounted.current.destroy();
      mounted.current = null;
      setPayment("");
      setChanged(true);
      if (check.body.page) setPage(check.body.page);
      setBusy(false);
      setLive(check.body.detail ?? fm(m.changed));
      return;
    }
    const result = await mounted.current.confirm(window.location.href);
    setBusy(false);
    if (result.error) {
      setError(result.error);
      setLive(fm(m.stateFailed, { reason: result.error }));
      return;
    }
    const next = await getPaymentStatus(token, payment, scope);
    if (next.status === 200)
      setStatus({
        ...next.body,
        status: (result.status as PaymentStatus["status"]) ?? next.body.status,
      });
  };

  if (missing)
    return (
      <section className="mx-auto max-w-xl p-4" data-pay-page="not-found">
        <p role="status">{fm(m.notFound)}</p>
      </section>
    );
  if (!page)
    return (
      <section className="mx-auto max-w-xl p-4" aria-busy>
        <p className="sr-only">{fm(m.loading)}</p>
        <SkeletonText lines={5} />
      </section>
    );

  const invoice = page.invoice;
  const currency = invoice?.currency ?? "CAD";
  const due = invoice ? Number(invoice.balance) : 0;
  const pending = page.payment?.pending;
  let chip: { label: string; tone: BadgeTone } | null = null;
  let message = "";
  if (page.state === "paid") {
    chip = { label: fm(m.chipPaid), tone: "success" };
    message = fm(m.statePaid);
  } else if (page.state === "void") {
    chip = { label: fm(m.chipVoid), tone: "neutral" };
    message = fm(m.stateVoid);
  } else if (page.state === "expired" || page.state === "revoked" || page.state === "draft") {
    chip = { label: fm(m.chipExpired), tone: "neutral" };
    message = fm(m.stateExpired, { org: page.organisation.name });
  } else if (pending && pending.count > 0) {
    chip = { label: fm(m.chipPending), tone: "info" };
    message = fm(m.statePending, { amount: money(pending.amount, currency) });
  } else if (page.payment && !page.payment.available) {
    chip = { label: fm(m.chipUnavailable), tone: "danger" };
    message = fm(m.stateUnavailable);
  } else if (invoice && Number(invoice.paid) > 0) {
    chip = { label: fm(m.chipPartial), tone: "warning" };
  }
  const succeeded = status?.status === "succeeded";
  const processing = status?.status === "processing";

  return (
    <section
      className="mx-auto flex max-w-xl flex-col gap-4 p-4"
      data-pay-page={page.state}
      aria-labelledby="pay-org"
    >
      <header className="flex items-center gap-3">
        <span
          aria-hidden
          className="flex h-11 w-11 items-center justify-center rounded-md bg-surface-accent font-bold text-fg-on-accent"
        >
          {page.organisation.name.slice(0, 2).toUpperCase()}
        </span>
        <div>
          <h1 id="pay-org" className="text-lg font-bold">
            {page.organisation.name}
          </h1>
          {invoice && (
            <p className="text-sm text-fg-muted">
              {page.kind === "statement"
                ? fm(m.statementHeader, {
                    customer: invoice.customer,
                    count: invoice.lines.length,
                  })
                : invoice.due_date
                  ? fm(m.invoiceDue, { number: invoice.number, date: invoice.due_date })
                  : fm(m.invoiceOnly, { number: invoice.number })}
            </p>
          )}
        </div>
      </header>

      {page.superseded && !changed && (
        <p
          role="note"
          className="rounded-md bg-surface-info-subtle p-3 text-sm text-fg-info"
          data-pay-banner="superseded"
        >
          {fm(m.superseded, { to: page.superseded.to, date: page.superseded.on })}
        </p>
      )}
      {(changed || updated) && (
        <p
          role="alert"
          className="rounded-md bg-surface-warning-subtle p-3 text-sm text-fg-warning"
          data-pay-banner="changed"
        >
          {fm(m.changed)}
        </p>
      )}

      {chip && (
        <div>
          <Badge tone={chip.tone} dot>
            {chip.label}
          </Badge>
        </div>
      )}
      {message && <p className="font-semibold">{message}</p>}

      {succeeded && status ? (
        <div
          className="flex flex-col gap-2 rounded-lg border border-border p-4"
          data-pay-receipt=""
        >
          <h2 className="text-lg font-bold">{fm(m.receiptTitle)}</h2>
          <p>
            {fm(m.receiptLine, {
              amount: money(status.amount, status.currency),
              method: status.method,
            })}
          </p>
          <dl className="grid grid-cols-2 gap-1 text-sm">
            <dt className="text-fg-muted">{fm(m.invoiceRow)}</dt>
            <dd className="text-end">{invoice?.number}</dd>
            <dt className="text-fg-muted">{fm(m.paidTo)}</dt>
            <dd className="text-end">{page.organisation.name}</dd>
            {status.receipt_number && (
              <>
                <dt className="text-fg-muted">{fm(m.receiptNumber)}</dt>
                <dd className="text-end">{status.receipt_number}</dd>
              </>
            )}
            <dt className="text-fg-muted">{fm(m.remaining)}</dt>
            <dd className="text-end">{money(status.balance, status.currency)}</dd>
          </dl>
          {status.receipt_available ? (
            <a
              href={receiptUrl(token, payment, scope)}
              className="n9-press inline-flex min-h-touch-target items-center justify-center rounded-[0.8125rem] bg-surface-accent px-4 font-semibold text-fg-on-accent hover:bg-surface-accent-hover"
              download
            >
              {fm(m.download)}
            </a>
          ) : (
            <p className="text-sm text-fg-muted">{fm(m.receiptPreparing)}</p>
          )}
          <p className="text-sm text-fg-muted">{fm(m.emailed)}</p>
        </div>
      ) : processing ? (
        <p className="font-semibold" data-pay-pending="">
          {fm(m.statePending, { amount: money(status!.amount, status!.currency) })}
        </p>
      ) : (
        invoice &&
        page.state === "payable" && (
          <>
            <div>
              <p className="text-sm text-fg-muted">{fm(m.amountDue)}</p>
              <p className="figure text-3xl" data-pay-amount="">
                {money(invoice.balance, currency)}
              </p>
              <p className="text-sm text-fg-muted">
                {fm(m.paidSoFar, { currency, paid: money(invoice.paid, currency) })}
              </p>
            </div>
            <details className="rounded-md border border-border p-3" data-pay-summary="">
              <summary className="cursor-pointer font-semibold">
                {page.kind === "statement"
                  ? fm(m.statementSummary, { count: invoice.lines.length })
                  : fm(m.summaryLine, { count: invoice.lines.length })}
              </summary>
              <div className="relative overflow-x-auto" data-table-scroll="">
                <table className="mt-2 w-full text-sm">
                  <thead>
                    <tr>
                      <th className="text-start">{fm(m.item)}</th>
                      <th className="text-end">{fm(m.qty)}</th>
                      <th className="text-end">{fm(m.rate)}</th>
                      <th className="text-end">{fm(m.amount)}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {invoice.lines.map((line, index) => (
                      <tr key={index}>
                        <td>{line.description}</td>
                        <td className="text-end">{line.quantity}</td>
                        <td className="text-end">{money(line.unit_price, currency)}</td>
                        <td className="text-end">{money(line.amount, currency)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <dl className="mt-2 grid grid-cols-2 gap-1 text-sm">
                <dt>{fm(m.subtotal)}</dt>
                <dd className="text-end">{money(invoice.subtotal, currency)}</dd>
                {invoice.taxes.map((tax) => (
                  <div key={tax.name} className="contents">
                    <dt>{tax.name}</dt>
                    <dd className="text-end">{money(tax.amount, currency)}</dd>
                  </div>
                ))}
                <dt className="font-semibold">{fm(m.total)}</dt>
                <dd className="text-end font-semibold">{money(invoice.total, currency)}</dd>
                <dt>{fm(m.paid)}</dt>
                <dd className="text-end">{money(invoice.paid, currency)}</dd>
              </dl>
            </details>
            {payable && (
              <form
                onSubmit={(event) => {
                  event.preventDefault();
                  void pay();
                }}
                className="flex flex-col gap-3"
              >
                <div ref={holder} data-pay-element="" className="min-h-24" />
                {mountFailed && <p role="alert">{fm(m.stateUnavailable)}</p>}
                <Button
                  type="submit"
                  size="md"
                  className="min-h-12 w-full text-base"
                  loading={busy}
                  disabled={!payment || due <= 0}
                >
                  {fm(m.payButton, { amount: money(invoice.balance, currency) })}
                </Button>
                {error && (
                  <p role="alert" className="text-sm text-fg-danger">
                    {fm(m.stateFailed, { reason: error })}
                  </p>
                )}
              </form>
            )}
            {page.payment && !page.payment.available && (
              <Button variant="secondary" onClick={() => void load()}>
                {fm(m.retry)}
              </Button>
            )}
            <p className="text-center text-xs text-fg-muted">{fm(m.trust)}</p>
          </>
        )
      )}
      <p aria-live="polite" role="status" className="sr-only" data-pay-live="">
        {live}
      </p>
    </section>
  );
}
