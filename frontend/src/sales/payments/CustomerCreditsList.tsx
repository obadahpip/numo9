"use client";

/**
 * Customer credits (D-05-T11), `/o/:org/sales/customer-credits` (`?customer=` for one customer):
 * overpayments and prepayments with what each has left. **Apply to invoices** opens the apply
 * panel — the customer's invoices that owe money, oldest due first, an amount per invoice, checked
 * as it is typed (≤ what the invoice owes, the total ≤ what the credit has left; the server checks
 * the same, D-05-T04) and sent in one request; the invoices then owe that much less (the panel
 * reloads them). **Refund** records money paid back to the customer from a bank account (D-05-T06).
 */
import {
  Button,
  EmptyState,
  ErrorState,
  Input,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { bankingApi, type BankAccount } from "@/banking/api";
import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";

import { cents, money, planOf } from "./allocation";
import { creditsApi, paymentsUrl, type CreditList, type CreditRow, type OpenInvoice } from "./api";
import { ccm } from "./creditMessages";

const today = () => new Date().toISOString().slice(0, 10);
const field = "flex flex-col gap-1 text-sm font-medium text-fg";
const select = "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";
const SHOW = ["open", "used", "all"] as const;
type Show = (typeof SHOW)[number];

function ApplyPanel({
  org,
  credit,
  onDone,
}: Readonly<{ org: string; credit: CreditRow; onDone: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [invoices, setInvoices] = useState<OpenInvoice[] | null>(null);
  const [left, setLeft] = useState(credit.remaining);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  const load = useCallback(
    () =>
      creditsApi
        .invoices(org, credit.id)
        .then((r) => {
          setInvoices(r.status === 200 ? r.body.results : []);
          if (r.status === 200) setLeft(r.body.remaining);
        })
        .catch(() => setInvoices([])),
    [org, credit.id],
  );
  useEffect(() => {
    void load();
  }, [load]);

  const rows = useMemo(() => invoices ?? [], [invoices]);
  const total = rows.reduce((sum, row) => sum + Math.max(0, cents(amounts[row.id] ?? "")), 0);
  const over = rows.find((row) => cents(amounts[row.id] ?? "") > cents(row.amount_due));
  const problem = over
    ? fm(ccm.overInvoice, { invoice: over.number, owed: formatMoney(over.amount_due, { locale }) })
    : total > cents(left)
      ? fm(ccm.overCredit, { left: formatMoney(left, { locale }) })
      : null;

  const apply = async () => {
    const applications = planOf(rows, amounts);
    if (!applications.length || problem || busy) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const result = await creditsApi.apply(org, credit.id, { applications });
    setBusy(false);
    if (result.status === 200) {
      setAmounts({});
      setLeft(result.body.remaining);
      setNotice(
        fm(ccm.applied, {
          amount: formatMoney(money(total), { locale }),
          count: applications.length,
        }),
      );
      void load(); // the invoices now owe less
      onDone();
    } else setError(firstError(result.body) ?? fm(ccm.actionFailed));
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-credit-apply={credit.id}
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(ccm.applyTitle, { customer: credit.customer.name })}
      </h2>
      <p className="text-sm text-fg-muted">{fm(ccm.applyHint)}</p>
      {invoices === null ? (
        <Skeleton className="h-24" />
      ) : rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(ccm.applyNone)}</p>
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="py-1 text-start">
                    {fm(ccm.colInvoice)}
                  </th>
                  <th scope="col" className="py-1 text-start">
                    {fm(ccm.colDue)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(ccm.colOwed)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(ccm.colApply)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id} className="border-t border-border" data-open-invoice={row.id}>
                    <td className="py-2">
                      <Link href={row.url} className="text-fg-link underline">
                        {row.number}
                      </Link>
                    </td>
                    <td className="py-2 tabular-nums">
                      {row.due_date ? formatDate(row.due_date, { locale }) : ""}
                    </td>
                    <td className="py-2 text-end tabular-nums" data-owed="">
                      {formatMoney(row.amount_due, { locale })}
                    </td>
                    <td className="py-2 text-end">
                      <Input
                        inputMode="decimal"
                        className="ms-auto w-32 text-end"
                        aria-label={fm(ccm.applyFor, { invoice: row.number })}
                        value={amounts[row.id] ?? ""}
                        onChange={(e) =>
                          setAmounts((current) => ({ ...current, [row.id]: e.target.value }))
                        }
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="text-sm text-fg tabular-nums" data-apply-total="">
            {fm(ccm.applyTotal, {
              amount: formatMoney(money(total), { locale }),
              left: formatMoney(left, { locale }),
            })}
          </p>
          {problem || error ? (
            <p role="alert" className="text-sm text-fg-danger">
              {problem ?? error}
            </p>
          ) : null}
          <div>
            <Button
              type="button"
              variant="primary"
              disabled={busy || total <= 0 || Boolean(problem)}
              onClick={() => void apply()}
            >
              {busy ? fm(ccm.busy) : fm(ccm.applyButton)}
            </Button>
          </div>
        </>
      )}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
    </section>
  );
}

function RefundForm({
  org,
  credit,
  onDone,
}: Readonly<{ org: string; credit: CreditRow; onDone: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [banks, setBanks] = useState<BankAccount[]>([]);
  const [bank, setBank] = useState("");
  const [date, setDate] = useState(today);
  const [amount, setAmount] = useState(credit.remaining);
  const [reference, setReference] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");
  useEffect(() => {
    void bankingApi
      .accounts(org)
      .then((r) => {
        const found = r.status === 200 ? r.body.results : [];
        setBanks(found);
        if (found.length === 1) setBank(found[0]!.id);
      })
      .catch(() => setBanks([]));
  }, [org]);
  const submit = async () => {
    if (!bank || busy || cents(amount) <= 0) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const value = money(cents(amount));
    const result = await creditsApi.refund(org, credit.id, {
      bank_account: bank,
      date,
      amount: value,
      reference,
    });
    setBusy(false);
    if (result.status === 200) {
      setNotice(fm(ccm.refunded, { amount: formatMoney(value, { locale }) }));
      setAmount(result.body.remaining);
      onDone();
    } else setError(firstError(result.body) ?? fm(ccm.actionFailed));
  };
  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-credit-refund={credit.id}
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(ccm.refundTitle, { customer: credit.customer.name })}
      </h2>
      <p className="text-sm text-fg-muted">{fm(ccm.refundHint)}</p>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {fm(ccm.refundBank)}
          <select value={bank} onChange={(e) => setBank(e.target.value)} className={select}>
            <option value="">{fm(ccm.chooseBank)}</option>
            {banks.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(ccm.refundDate)}
          <Input type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className={field}>
          {fm(ccm.refundAmount)}
          <Input inputMode="decimal" value={amount} onChange={(e) => setAmount(e.target.value)} />
        </label>
        <label className={field}>
          {fm(ccm.refundReference)}
          <Input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
        <Button
          type="button"
          variant="secondary"
          disabled={busy || !bank || cents(amount) <= 0}
          onClick={() => void submit()}
        >
          {busy ? fm(ccm.busy) : fm(ccm.refundButton)}
        </Button>
      </div>
      {error ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error}
        </p>
      ) : null}
      <p role="status" className="text-sm text-fg">
        {notice}
      </p>
    </section>
  );
}

export function CustomerCreditsList({
  org,
  customer,
}: Readonly<{ org: string; customer?: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [show, setShow] = useState<Show>("open");
  const [page, setPage] = useState<CreditList | null>(null);
  const [failed, setFailed] = useState(false);
  const [action, setAction] = useState<{ id: string; kind: "apply" | "refund" } | null>(null);

  const load = useCallback(() => {
    setFailed(false);
    return creditsApi
      .list(org, { status: show, ...(customer ? { customer } : {}) })
      .then((r) => (r.status === 200 ? setPage(r.body) : setFailed(true)))
      .catch(() => setFailed(true));
  }, [org, show, customer]);
  useEffect(() => {
    void load();
  }, [load]);

  const open = page?.results.find((c) => c.id === action?.id) ?? null;
  // Keep the panel open after an action, even when the credit has left the "open" list.
  const [held, setHeld] = useState<CreditRow | null>(null);
  useEffect(() => {
    if (open) setHeld(open);
  }, [open]);
  const shown = action ? (open ?? held) : null;

  return (
    <div className="flex flex-col gap-5" data-customer-credits="">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
          {fm(ccm.title)}
        </h1>
        <Link
          href={paymentsUrl(org)}
          className="inline-flex min-h-touch-target items-center justify-center gap-2 rounded-md border px-4 text-sm font-semibold whitespace-nowrap transition-colors lg:pointer-fine:min-h-control-md border-border-strong bg-surface text-fg hover:bg-surface-muted"
        >
          {fm(ccm.payments)}
        </Link>
      </div>
      <p className="text-sm text-fg-muted">{fm(ccm.intro)}</p>
      <div className="flex flex-wrap items-end justify-between gap-3">
        <label className={field}>
          {fm(ccm.show)}
          <select value={show} onChange={(e) => setShow(e.target.value as Show)} className={select}>
            {SHOW.map((value) => (
              <option key={value} value={value}>
                {fm(ccm.showOption, { status: value })}
              </option>
            ))}
          </select>
        </label>
        {page ? (
          <p className="text-sm font-semibold text-fg tabular-nums" data-total-left="">
            {fm(ccm.totalLeft, { amount: formatMoney(page.total_remaining, { locale }) })}
          </p>
        ) : null}
      </div>
      {failed ? (
        <ErrorState title={fm(ccm.failed)} retryLabel={fm(ccm.retry)} onRetry={() => void load()} />
      ) : page === null ? (
        <Skeleton className="h-48" />
      ) : page.results.length === 0 ? (
        <EmptyState title={fm(ccm.emptyTitle)} body={fm(ccm.emptyBody)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(ccm.colCustomer)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(ccm.colSource)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(ccm.colDate)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(ccm.colAmount)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(ccm.colLeft)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(ccm.colActions)}
                </th>
              </tr>
            </thead>
            <tbody>
              {page.results.map((item) => (
                <tr key={item.id} className="border-t border-border" data-credit={item.id}>
                  <td className="py-2">{item.customer.name}</td>
                  <td className="py-2">
                    {item.payment ? (
                      <Link href={item.payment.url} className="text-fg-link underline">
                        {fm(ccm.source, { source: item.source })}
                      </Link>
                    ) : (
                      fm(ccm.source, { source: item.source })
                    )}
                  </td>
                  <td className="py-2 tabular-nums">{formatDate(item.date, { locale })}</td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(item.amount, { locale })}
                  </td>
                  <td className="py-2 text-end tabular-nums" data-left="">
                    {formatMoney(item.remaining, { locale })}
                  </td>
                  <td className="py-2">
                    {cents(item.remaining) > 0 ? (
                      <div className="flex justify-end gap-2">
                        <Button
                          type="button"
                          variant="secondary"
                          aria-pressed={action?.id === item.id && action.kind === "apply"}
                          onClick={() => setAction({ id: item.id, kind: "apply" })}
                        >
                          {fm(ccm.apply)}
                        </Button>
                        <Button
                          type="button"
                          variant="ghost"
                          aria-pressed={action?.id === item.id && action.kind === "refund"}
                          onClick={() => setAction({ id: item.id, kind: "refund" })}
                        >
                          {fm(ccm.refund)}
                        </Button>
                      </div>
                    ) : null}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {action && shown ? (
        <div className="flex flex-col gap-2">
          {action.kind === "apply" ? (
            <ApplyPanel key={shown.id} org={org} credit={shown} onDone={() => void load()} />
          ) : (
            <RefundForm key={shown.id} org={org} credit={shown} onDone={() => void load()} />
          )}
          <div>
            <Button type="button" variant="ghost" onClick={() => setAction(null)}>
              {fm(ccm.close)}
            </Button>
          </div>
        </div>
      ) : null}
    </div>
  );
}
