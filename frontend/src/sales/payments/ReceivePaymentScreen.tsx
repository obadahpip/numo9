"use client";

/**
 * Receive payment (D-05-T09), `/o/:org/sales/payments/new`: one screen — customer, date received,
 * amount, the bank account it went into, reference — over the **allocation table**: the
 * customer's invoices with money owed, oldest due first, each with what it owes and the part of
 * the payment it takes. The table **auto-allocates** as the amount is typed (oldest due first)
 * until an amount is edited by hand; **Auto-allocate** applies the plan again. The running
 * **unallocated** amount is shown, and when something is left over a plain-language notice says it
 * is kept as a credit for the customer (an overpayment, or a prepayment when no invoice is paid).
 * An amount above what an invoice owes, or a total above the payment, is flagged before anything
 * is sent; the server checks the same (D-05-T02). A payment dated before an invoice it pays is
 * warned about (D-05 edge case), not refused.
 *
 * **Record payment** from an invoice (D-05-T10) opens this screen with `invoice`: the customer, the
 * amount (what the invoice still owes) and the allocation to that invoice are prefilled. When the
 * customer already has unused credit, a notice says so and links to the customer credits, where it
 * can be applied to the invoice instead of recording new money.
 */
import { Badge, Button, Input, Skeleton, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { bankingApi, type BankAccount } from "@/banking/api";
import { contactsApi, type ContactSummary } from "@/contacts/api";
import { DiscountCountdown } from "@/documents/EarlyDiscountNotice";
import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";
import { invoicesApi } from "@/sales/invoices/api";

import { allocationState, autoAllocate, cents, money, planOf } from "./allocation";
import { customerCreditsUrl, paymentsApi, paymentsUrl, type OpenInvoices } from "./api";
import { pm } from "./messages";

const today = () => new Date().toISOString().slice(0, 10);
const field = "flex flex-col gap-1 text-sm font-medium text-fg";
const select = "min-h-touch-target rounded-md border border-border bg-surface px-2 text-sm text-fg";

export interface ReceivePaymentProps {
  org: string;
  navigate: (href: string) => void;
  /** Record payment from this invoice (D-05-T10): customer, amount and allocation prefilled. */
  invoice?: string;
}

export function ReceivePaymentScreen({ org, navigate, invoice }: Readonly<ReceivePaymentProps>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [customers, setCustomers] = useState<ContactSummary[]>([]);
  const [banks, setBanks] = useState<BankAccount[] | null>(null);
  const [customer, setCustomer] = useState("");
  const [date, setDate] = useState(today);
  const [amount, setAmount] = useState("");
  const [bank, setBank] = useState("");
  const [reference, setReference] = useState("");
  const [open, setOpen] = useState<OpenInvoices | null>(null);
  const [loading, setLoading] = useState(false);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  /** The amounts follow the amount received until one is edited by hand. */
  const [manual, setManual] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [from, setFrom] = useState<string | null>(null);

  useEffect(() => {
    void contactsApi
      .list(org, { status: "active", role: "customer" })
      .then((r) => setCustomers(r.status === 200 ? r.body.results : []))
      .catch(() => setCustomers([]));
    void bankingApi
      .accounts(org)
      .then((r) => {
        const found = r.status === 200 ? r.body.results : [];
        setBanks(found);
        if (found.length === 1) setBank(found[0]!.id);
      })
      .catch(() => setBanks([]));
  }, [org]);

  const loadOpen = useCallback(
    (who: string) => {
      setOpen(null);
      setAmounts({});
      if (!who) return Promise.resolve(null);
      setLoading(true);
      return paymentsApi
        .openInvoices(org, who)
        .then((r) => {
          const found = r.status === 200 ? r.body : null;
          setOpen(found);
          return found;
        })
        .catch(() => null)
        .finally(() => setLoading(false));
    },
    [org],
  );

  useEffect(() => {
    if (!invoice) return;
    let current = true;
    void invoicesApi
      .get(org, invoice)
      .then(async (r) => {
        if (!current || r.status !== 200) return;
        const shown = r.body;
        setFrom(shown.number);
        setCustomer(shown.customer.id);
        setManual(true);
        const found = await loadOpen(shown.customer.id);
        if (!current) return;
        const owed = found?.results.find((row) => row.id === invoice)?.amount_due;
        const due = owed ?? shown.amount_due;
        setAmount(due);
        setAmounts(owed ? { [invoice]: owed } : {});
      })
      .catch(() => undefined);
    return () => {
      current = false;
    };
  }, [org, invoice, loadOpen]);

  const rows = useMemo(() => open?.results ?? [], [open]);

  useEffect(() => {
    if (!manual) setAmounts(autoAllocate(rows, amount));
  }, [rows, amount, manual]);

  const state = allocationState(rows, amounts, amount);
  const name = open?.customer.name ?? customers.find((c) => c.id === customer)?.display_name ?? "";
  const extra = formatMoney(money(Math.max(0, state.unallocated)), { locale });
  const problem = state.overInvoice
    ? fm(pm.overInvoice, {
        invoice: state.overInvoice.number,
        owed: formatMoney(state.overInvoice.amount_due, { locale }),
      })
    : state.overPayment
      ? fm(pm.overPayment, { over: formatMoney(money(-state.unallocated), { locale }) })
      : null;
  const notice =
    problem || cents(amount) <= 0 || state.unallocated <= 0 || !customer
      ? null
      : state.allocated > 0
        ? fm(pm.overpaymentNotice, { customer: name, extra })
        : fm(pm.prepaymentNotice, { customer: name, extra });
  const earlier = rows.find((row) => cents(amounts[row.id] ?? "") > 0 && date && row.date > date);
  const available = cents(open?.credit_available ?? "");
  const ready = Boolean(customer && bank && date && cents(amount) > 0 && !problem);

  const chooseCustomer = (who: string) => {
    setCustomer(who);
    setManual(false);
    void loadOpen(who);
  };

  const edit = (id: string, value: string) => {
    setManual(true);
    setAmounts((current) => ({ ...current, [id]: value }));
  };

  const submit = async () => {
    if (!ready || busy) return;
    setBusy(true);
    setError(null);
    const result = await paymentsApi.create(org, {
      customer,
      bank_account: bank,
      date,
      amount: money(cents(amount)),
      reference,
      allocations: planOf(rows, amounts),
    });
    setBusy(false);
    if (result.status === 201) navigate(paymentsUrl(org, result.body.id));
    else setError(firstError(result.body) ?? fm(pm.failed));
  };

  return (
    <form
      className="flex min-w-0 max-w-5xl flex-col gap-5"
      aria-labelledby={`${ids}-title`}
      data-receive-payment=""
      onSubmit={(e) => {
        e.preventDefault();
        void submit();
      }}
    >
      <h1 id={`${ids}-title`} className="text-2xl font-semibold tracking-tight text-fg">
        {fm(pm.receive)}
      </h1>
      {from ? (
        <p className="text-sm text-fg-muted" data-from-invoice="">
          {fm(pm.fromInvoice, { invoice: from })}
        </p>
      ) : null}
      <fieldset className="grid gap-4 sm:grid-cols-2 lg:grid-cols-5" aria-label={fm(pm.form)}>
        <label className={field}>
          {fm(pm.customer)}
          <select
            value={customer}
            onChange={(e) => chooseCustomer(e.target.value)}
            required
            className={select}
          >
            <option value="">{fm(pm.chooseCustomer)}</option>
            {customers.map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(pm.date)}
          <Input type="date" value={date} required onChange={(e) => setDate(e.target.value)} />
        </label>
        <label className={field}>
          {fm(pm.amount)}
          <Input
            inputMode="decimal"
            className="text-end"
            value={amount}
            required
            onChange={(e) => setAmount(e.target.value)}
          />
        </label>
        <label className={field}>
          {fm(pm.bank)}
          <select
            value={bank}
            onChange={(e) => setBank(e.target.value)}
            required
            className={select}
          >
            <option value="">{fm(pm.chooseBank)}</option>
            {(banks ?? []).map((item) => (
              <option key={item.id} value={item.id}>
                {item.display_name}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(pm.reference)}
          <Input value={reference} onChange={(e) => setReference(e.target.value)} />
        </label>
      </fieldset>
      {customer && available > 0 ? (
        <p
          className="flex flex-wrap gap-x-2 rounded-md bg-surface-muted p-3 text-sm text-fg"
          data-available-credit=""
        >
          <span>
            {fm(from ? pm.availableCreditInvoice : pm.availableCredit, {
              customer: name,
              amount: formatMoney(money(available), { locale }),
            })}
          </span>
          <Link href={customerCreditsUrl(org, customer)} className="text-fg-link underline">
            {fm(pm.applyCredit)}
          </Link>
        </p>
      ) : null}
      {banks !== null && banks.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(pm.noBank)}</p>
      ) : null}

      <section
        aria-labelledby={`${ids}-alloc`}
        className="flex flex-col gap-3 rounded-md border border-border p-4"
        data-allocation-table=""
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 id={`${ids}-alloc`} className="text-base font-semibold text-fg">
            {fm(pm.allocationTitle)}
          </h2>
          {rows.length ? (
            <div className="flex gap-2">
              <Button
                type="button"
                variant="secondary"
                onClick={() => {
                  setManual(false);
                  setAmounts(autoAllocate(rows, amount));
                }}
              >
                {fm(pm.autoAllocate)}
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => {
                  setManual(true);
                  setAmounts({});
                }}
              >
                {fm(pm.clear)}
              </Button>
            </div>
          ) : null}
        </div>
        <p className="text-sm text-fg-muted">{fm(pm.allocationHint)}</p>
        {!customer ? (
          <p className="text-sm text-fg-muted">{fm(pm.pickCustomerFirst)}</p>
        ) : loading ? (
          <Skeleton className="h-24" />
        ) : rows.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(pm.noOpenInvoices)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" aria-labelledby={`${ids}-alloc`}>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="py-1 text-start">
                    {fm(pm.colInvoice)}
                  </th>
                  <th scope="col" className="py-1 text-start">
                    {fm(pm.colDate)}
                  </th>
                  <th scope="col" className="py-1 text-start">
                    {fm(pm.colDue)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(pm.colOwed)}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {fm(pm.colAllocate)}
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
                      {row.reference ? (
                        <span className="ms-2 text-xs text-fg-muted">{row.reference}</span>
                      ) : null}
                      {row.discount_available ? (
                        <span className="ms-2 inline-flex gap-1" data-discount-badge="">
                          <Badge tone="success">
                            {fm(pm.discountBadge, {
                              amount: formatMoney(row.discount_available, { locale }),
                              pay: formatMoney(row.discount_pay ?? row.amount_due, { locale }),
                            })}
                          </Badge>
                          {row.discount_days_left !== null &&
                          row.discount_days_left !== undefined ? (
                            <DiscountCountdown days={row.discount_days_left} />
                          ) : null}
                        </span>
                      ) : null}
                    </td>
                    <td className="py-2 tabular-nums">{formatDate(row.date, { locale })}</td>
                    <td className="py-2 tabular-nums">
                      {row.due_date ? formatDate(row.due_date, { locale }) : ""}
                    </td>
                    <td className="py-2 text-end tabular-nums">
                      {formatMoney(row.amount_due, { locale })}
                    </td>
                    <td className="py-2 text-end">
                      <Input
                        inputMode="decimal"
                        className="ms-auto w-32 text-end"
                        aria-label={fm(pm.allocateFor, { invoice: row.number })}
                        value={amounts[row.id] ?? ""}
                        onChange={(e) => edit(row.id, e.target.value)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        <div className="flex flex-wrap justify-end gap-6 text-sm tabular-nums">
          <span data-allocated="">
            {fm(pm.allocated, { amount: formatMoney(money(state.allocated), { locale }) })}
          </span>
          <span className="font-semibold" data-unallocated="">
            {fm(pm.unallocated, { amount: formatMoney(money(state.unallocated), { locale }) })}
          </span>
        </div>
        {problem ? (
          <p role="alert" className="text-sm text-fg-danger">
            {problem}
          </p>
        ) : null}
        {notice ? (
          <p className="rounded-md bg-surface-muted p-3 text-sm text-fg" data-credit-notice="">
            {notice}
          </p>
        ) : null}
        {earlier ? (
          <p className="text-sm text-fg-warning" data-date-warning="">
            {fm(pm.dateWarning, {
              invoice: earlier.number,
              date: formatDate(earlier.date, { locale }),
            })}
          </p>
        ) : null}
      </section>

      {error ? (
        <p role="alert" className="text-sm font-semibold text-fg-danger" data-refusal="">
          {error}
        </p>
      ) : null}
      <div className="flex items-center gap-3">
        <Button type="submit" variant="primary" disabled={!ready || busy}>
          {busy ? fm(pm.busy) : fm(pm.save)}
        </Button>
        <Link href={paymentsUrl(org)} className="text-sm text-fg-link underline">
          {fm(pm.cancel)}
        </Link>
      </div>
    </form>
  );
}
