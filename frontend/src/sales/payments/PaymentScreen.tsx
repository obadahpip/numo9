"use client";

/**
 * One payment received (D-05-T09), `/o/:org/sales/payments/:id`: the customer, date, bank account,
 * amount and reference; the invoices it was allocated to (removed allocations kept, marked); what
 * it kept as a credit, with a link to the customer credits; and **Delete payment** with a reason —
 * the payment is voided (the server refuses a reconciled payment and names the reconciliation).
 */
import {
  Badge,
  Button,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useState } from "react";

import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";

import { customerCreditsUrl, paymentsApi, paymentsUrl, type Payment } from "./api";
import { pm } from "./messages";

export function PaymentScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [payment, setPayment] = useState<Payment | null>(null);
  const [failed, setFailed] = useState(false);
  const [reason, setReason] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  const load = useCallback(() => {
    setFailed(false);
    return paymentsApi
      .get(org, id)
      .then((r) => (r.status === 200 ? setPayment(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, id]);
  useEffect(() => {
    void load();
  }, [load]);

  if (failed)
    return (
      <ErrorState title={fm(pm.notFound)} retryLabel={fm(pm.retry)} onRetry={() => void load()} />
    );
  if (payment === null) return <Skeleton className="h-64" />;

  const remove = async () => {
    if (!reason.trim() || busy) return;
    setBusy(true);
    setError(null);
    const result = await paymentsApi.remove(org, id, reason.trim());
    setBusy(false);
    if (result.status === 200) {
      setPayment(result.body);
      setNotice(fm(pm.deleted));
    } else setError(firstError(result.body) ?? fm(pm.failed));
  };

  const credit = payment.credits.reduce((sum, c) => sum + Number(c.amount), 0);
  const field = "flex flex-col gap-1 text-sm font-medium text-fg";
  return (
    <div className="flex min-w-0 max-w-4xl flex-col gap-5" data-payment-screen={payment.id}>
      <div className="flex flex-wrap items-center gap-3">
        <h1 className="text-2xl font-semibold tracking-tight text-fg">
          {fm(pm.title, { customer: payment.customer.name })}
        </h1>
        <Badge tone={payment.status === "void" ? "neutral" : "success"}>
          {fm(pm.status, { status: payment.status })}
        </Badge>
      </div>
      <dl className="grid gap-3 text-sm md:grid-cols-3">
        <div>
          <dt className="text-fg-muted">{fm(pm.date)}</dt>
          <dd className="tabular-nums">{formatDate(payment.date, { locale })}</dd>
        </div>
        <div>
          <dt className="text-fg-muted">{fm(pm.amount)}</dt>
          <dd className="tabular-nums" data-amount="">
            {formatMoney(payment.amount, { locale })}
          </dd>
        </div>
        <div>
          <dt className="text-fg-muted">{fm(pm.bank)}</dt>
          <dd>{payment.bank_account.name}</dd>
        </div>
        {payment.reference ? (
          <div>
            <dt className="text-fg-muted">{fm(pm.reference)}</dt>
            <dd>{payment.reference}</dd>
          </div>
        ) : null}
      </dl>
      {payment.journal ? (
        <Link href={payment.journal} className="text-sm text-fg-link underline">
          {fm(pm.journal)}
        </Link>
      ) : null}
      {payment.reconciled ? (
        <p className="text-sm text-fg-muted">
          {fm(pm.reconciled, { bank: payment.reconciled.bank_account })}
        </p>
      ) : null}

      <section aria-labelledby={`${ids}-alloc`} className="flex flex-col gap-2">
        <h2 id={`${ids}-alloc`} className="text-base font-semibold text-fg">
          {fm(pm.allocationsTitle)}
        </h2>
        {payment.allocations.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(pm.noAllocations)}</p>
        ) : (
          <ul className="flex flex-col gap-1 text-sm" data-allocations="">
            {payment.allocations.map((a) => (
              <li key={a.id} className="flex flex-wrap items-center gap-3">
                <Link href={a.invoice.url} className="text-fg-link underline">
                  {a.invoice.number}
                </Link>
                <span className="tabular-nums">{formatMoney(a.amount, { locale })}</span>
                {a.removed_at ? <Badge tone="neutral">{fm(pm.removed)}</Badge> : null}
              </li>
            ))}
          </ul>
        )}
        {credit > 0 ? (
          <p className="flex flex-wrap gap-x-2 text-sm text-fg" data-credit-left="">
            <span>
              {fm(pm.creditLeft, {
                amount: formatMoney(credit.toFixed(2), { locale }),
                customer: payment.customer.name,
              })}
            </span>
            <Link
              href={customerCreditsUrl(org, payment.customer.id)}
              className="text-fg-link underline"
            >
              {fm(pm.viewCredits)}
            </Link>
          </p>
        ) : null}
      </section>

      {payment.status === "posted" ? (
        <section
          aria-labelledby={`${ids}-delete`}
          className="flex flex-col gap-3 rounded-md border border-border p-4"
        >
          <h2 id={`${ids}-delete`} className="text-base font-semibold text-fg">
            {fm(pm.deleteTitle)}
          </h2>
          <p className="text-sm text-fg-muted">{fm(pm.deleteHint)}</p>
          <div className="flex flex-wrap items-end gap-3">
            <label className={field}>
              {fm(pm.deleteReason)}
              <Input value={reason} onChange={(e) => setReason(e.target.value)} />
            </label>
            <Button
              type="button"
              variant="danger"
              disabled={busy || !reason.trim()}
              onClick={() => void remove()}
            >
              {busy ? fm(pm.busy) : fm(pm.deleteButton)}
            </Button>
          </div>
        </section>
      ) : null}
      {error ? (
        <p role="alert" className="text-sm font-semibold text-fg-danger" data-refusal="">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
      <Link href={paymentsUrl(org)} className="text-sm text-fg-link underline">
        {fm(pm.listTitle)}
      </Link>
    </div>
  );
}
