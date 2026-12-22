"use client";

/**
 * Batch builder (E-06-T12), `/o/:org/purchases/payment-batches/new`: choose the bank account, the
 * method (EFT file, cheques, bank payment) and the payment date; narrow the bills awaiting payment
 * with filter chips ("Due ≤ 7 days", "Overdue", "Discount ends soon") and a search; tick bills
 * (or "Select all shown"), adjust what each is paid; the totals bar keeps the count, suppliers,
 * cash paid and discounts in view. Early-payment discounts still open show as a "Save …" badge
 * and are taken by default (E-07). Bills of suppliers without EFT bank details can't be chosen
 * for an EFT batch (the reason is shown). Rules: `builder.ts`.
 */
import {
  Badge,
  Button,
  Checkbox,
  EmptyState,
  ErrorState,
  Input,
  RadioGroup,
  Select,
  Skeleton,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { bankingApi, type BankAccount } from "@/banking/api";
import { DiscountCountdown } from "@/documents/EarlyDiscountNotice";
import { useFormatMessage } from "@/i18n";

import { batchUrl, paymentsApi, type CandidateBill, type PaymentMethod } from "./api";
import {
  CHIPS,
  amountProblem,
  defaultAmount,
  discountOf,
  filterBills,
  totals,
  type Chip,
} from "./builder";
import { pbm } from "./messages";

const METHODS: readonly PaymentMethod[] = ["eft", "cheque", "bank"];
const PAYABLE_TYPES = new Set(["chequing", "savings", "cash", "line_of_credit"]);

function todayIso(): string {
  return new Date().toISOString().slice(0, 10);
}

type Chosen = Map<string, { amount: string; discount: string }>;

export function BatchBuilder({
  org,
  navigate,
  initialDate,
  initialSearch = "",
}: Readonly<{
  org: string;
  navigate?: (href: string) => void;
  /** Payment date to start with (FN-04-T14 "Schedule for the due date"); default today. */
  initialDate?: string;
  /** Search text to start with (the bill a "pay now or later" action came from). */
  initialSearch?: string;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [accounts, setAccounts] = useState<BankAccount[] | null>(null);
  const [bank, setBank] = useState("");
  const [method, setMethod] = useState<PaymentMethod>("cheque");
  const [paymentDate, setPaymentDate] = useState(() => initialDate || todayIso());
  const [reference, setReference] = useState("");
  const [bills, setBills] = useState<CandidateBill[] | null>(null);
  const [today, setToday] = useState(todayIso);
  const [failed, setFailed] = useState(false);
  const [chips, setChips] = useState<Set<Chip>>(() => new Set());
  const [text, setText] = useState(initialSearch);
  const [chosen, setChosen] = useState<Chosen>(() => new Map());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    void bankingApi.accounts(org).then((r) => {
      const usable =
        r.status === 200 ? r.body.results.filter((a) => PAYABLE_TYPES.has(a.type)) : [];
      setAccounts(usable);
      setBank((current) => current || usable[0]?.id || "");
    });
  }, [org]);

  const load = useCallback(() => {
    if (!bank) return;
    setFailed(false);
    setBills(null);
    void paymentsApi
      .candidates(org, bank, method)
      .then((r) => {
        if (r.status !== 200) return setFailed(true);
        setBills(r.body.results);
        setToday(r.body.today);
        // A bill that can't be paid by this method leaves the selection.
        setChosen((current) => {
          const next: Chosen = new Map();
          for (const bill of r.body.results)
            if (current.has(bill.id) && !bill.excluded) next.set(bill.id, current.get(bill.id)!);
          return next;
        });
      })
      .catch(() => setFailed(true));
  }, [org, bank, method]);
  useEffect(load, [load]);

  const shown = useMemo(
    () => filterBills(bills ?? [], chips, text, today),
    [bills, chips, text, today],
  );
  const selectable = shown.filter((b) => !b.excluded);
  const sum = totals(bills ?? [], chosen);
  const allShown = selectable.length > 0 && selectable.every((b) => chosen.has(b.id));

  const toggle = (bill: CandidateBill, on: boolean) =>
    setChosen((current) => {
      const next: Chosen = new Map(current);
      if (on) next.set(bill.id, { amount: defaultAmount(bill), discount: discountOf(bill) });
      else next.delete(bill.id);
      return next;
    });
  const toggleAll = (on: boolean) =>
    setChosen((current) => {
      const next: Chosen = new Map(current);
      for (const bill of selectable) {
        if (on && !next.has(bill.id))
          next.set(bill.id, { amount: defaultAmount(bill), discount: discountOf(bill) });
        if (!on) next.delete(bill.id);
      }
      return next;
    });
  const setAmount = (bill: CandidateBill, amount: string) =>
    setChosen((current) => {
      const next: Chosen = new Map(current);
      const row = next.get(bill.id);
      if (row) next.set(bill.id, { ...row, amount });
      return next;
    });
  const toggleChip = (chip: Chip) =>
    setChips((current) => {
      const next = new Set(current);
      if (next.has(chip)) next.delete(chip);
      else next.add(chip);
      return next;
    });

  const problems = (bills ?? []).filter(
    (b) => chosen.has(b.id) && amountProblem(b, chosen.get(b.id)!),
  );
  const create = async () => {
    setError("");
    if (chosen.size === 0) return setError(fm(pbm.chooseBills));
    if (problems.length > 0) return;
    setBusy(true);
    const result = await paymentsApi.create(org, {
      bank_account: bank,
      method,
      payment_date: paymentDate,
      reference,
      payments: (bills ?? [])
        .filter((b) => chosen.has(b.id))
        // The discount is the server's to work out at the payment date (E-07-T04).
        .map((b) => ({ bill: b.id, amount: chosen.get(b.id)!.amount })),
    });
    setBusy(false);
    if (result.status !== 201) return setError(result.body.detail || fm(pbm.failed));
    navigate?.(batchUrl(org, result.body.id));
  };

  if (accounts !== null && accounts.length === 0)
    return <EmptyState title={fm(pbm.builderTitle)} body={fm(pbm.noBankAccounts)} />;

  return (
    <div className="flex flex-col gap-5 pb-24" data-batch-builder="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pbm.builderTitle)}</h1>
      <div className="grid gap-4 md:grid-cols-4">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-bank`} className="text-sm font-medium text-fg">
            {fm(pbm.bankAccount)}
          </label>
          <Select
            id={`${ids}-bank`}
            value={bank}
            onValueChange={setBank}
            options={(accounts ?? []).map((a) => ({ value: a.id, label: a.display_name }))}
          />
        </div>
        <div className="flex flex-col gap-1">
          <span id={`${ids}-method`} className="text-sm font-medium text-fg">
            {fm(pbm.methodLabel)}
          </span>
          <RadioGroup
            aria-labelledby={`${ids}-method`}
            value={method}
            onValueChange={(v) => setMethod(v as PaymentMethod)}
            options={METHODS.map((m) => ({ value: m, label: fm(pbm.method, { method: m }) }))}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-date`} className="text-sm font-medium text-fg">
            {fm(pbm.paymentDate)}
          </label>
          <Input
            id={`${ids}-date`}
            type="date"
            value={paymentDate}
            onChange={(e) => setPaymentDate(e.target.value)}
          />
        </div>
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-ref`} className="text-sm font-medium text-fg">
            {fm(pbm.reference)}
          </label>
          <Input
            id={`${ids}-ref`}
            value={reference}
            maxLength={100}
            onChange={(e) => setReference(e.target.value)}
          />
        </div>
      </div>
      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label={fm(pbm.filters)} className="flex flex-wrap gap-2">
          {CHIPS.map((chip) => (
            <button
              key={chip}
              type="button"
              aria-pressed={chips.has(chip)}
              data-chip={chip}
              onClick={() => toggleChip(chip)}
              className={
                chips.has(chip)
                  ? "rounded-full border border-fg bg-surface-inverse px-3 py-1 text-sm text-fg-inverse"
                  : "rounded-full border border-border px-3 py-1 text-sm text-fg"
              }
            >
              {fm(pbm.chip, { chip })}
            </button>
          ))}
        </div>
        <Input
          type="search"
          aria-label={fm(pbm.search)}
          placeholder={fm(pbm.search)}
          value={text}
          onChange={(e) => setText(e.target.value)}
          className="max-w-xs"
        />
      </div>
      {failed ? (
        <ErrorState title={fm(pbm.listFailed)} retryLabel={fm(pbm.retry)} onRetry={load} />
      ) : bills === null ? (
        <Skeleton className="h-48" />
      ) : shown.length === 0 ? (
        <EmptyState title={fm(pbm.noBills)} />
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-candidates="">
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="w-10 py-1 text-start">
                  <Checkbox
                    aria-label={fm(pbm.selectAll)}
                    checked={allShown}
                    onCheckedChange={(v) => toggleAll(v === true)}
                  />
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.bill)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.supplier)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(pbm.dueDate)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pbm.amountDue)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(pbm.payAmount)}
                </th>
              </tr>
            </thead>
            <tbody>
              {shown.map((bill) => {
                const row = chosen.get(bill.id);
                const label = bill.number || bill.supplier_invoice_no;
                const problem = row ? amountProblem(bill, row) : null;
                return (
                  <tr key={bill.id} className="border-t border-border" data-bill={bill.id}>
                    <td className="py-2">
                      <Checkbox
                        aria-label={fm(pbm.selectBill, { bill: label })}
                        checked={Boolean(row)}
                        disabled={Boolean(bill.excluded)}
                        onCheckedChange={(v) => toggle(bill, v === true)}
                      />
                    </td>
                    <td className="py-2">
                      <div className="flex flex-wrap items-center gap-2">
                        <span className="font-medium">{label}</span>
                        {bill.discount ? (
                          <>
                            <Badge tone="success" data-discount-badge="">
                              {fm(pbm.discountBadge, {
                                amount: formatMoney(bill.discount.amount, { locale }),
                              })}
                            </Badge>
                            <DiscountCountdown days={bill.discount.days_left} />
                          </>
                        ) : null}
                      </div>
                      {bill.excluded ? (
                        <p className="text-xs text-fg-muted" data-excluded="">
                          {fm(pbm.excluded, { reason: bill.excluded })}
                        </p>
                      ) : null}
                    </td>
                    <td className="py-2">{bill.supplier.name}</td>
                    <td className="py-2 tabular-nums">
                      {bill.due_date ? formatDate(bill.due_date, { locale }) : ""}
                    </td>
                    <td className="py-2 text-end tabular-nums">
                      {formatMoney(bill.amount_due, { locale })}
                    </td>
                    <td className="py-2 text-end">
                      {row ? (
                        <>
                          <Input
                            numeric
                            inputMode="decimal"
                            aria-label={fm(pbm.payAmountFor, { bill: label })}
                            value={row.amount}
                            invalid={Boolean(problem)}
                            onChange={(e) => setAmount(bill, e.target.value)}
                            className="ms-auto w-32"
                          />
                          {problem ? (
                            <p className="text-xs text-fg-danger" role="alert">
                              {problem === "over"
                                ? fm(pbm.overBill, { bill: label })
                                : fm(pbm.notPositive)}
                            </p>
                          ) : null}
                        </>
                      ) : null}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <section
        aria-label={fm(pbm.totalsBar)}
        data-totals=""
        className="fixed inset-x-0 bottom-0 z-10 flex flex-wrap items-center justify-end gap-4 border-t border-border bg-surface px-6 py-3"
      >
        <span data-totals-count="">
          {fm(pbm.totalsCount, { count: sum.count, suppliers: sum.suppliers })}
        </span>
        <span className="tabular-nums" data-totals-discount="">
          {fm(pbm.totalsDiscount, { amount: formatMoney(sum.discount, { locale }) })}
        </span>
        <strong className="tabular-nums" data-totals-amount="">
          {fm(pbm.totalsPaid, { amount: formatMoney(sum.amount, { locale }) })}
        </strong>
        {error ? (
          <span role="alert" className="text-sm text-fg-danger">
            {error}
          </span>
        ) : null}
        <Button onClick={() => void create()} loading={busy} disabled={!bank}>
          {fm(pbm.createBatch)}
        </Button>
      </section>
    </div>
  );
}
