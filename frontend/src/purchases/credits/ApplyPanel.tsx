"use client";

/**
 * The apply panel of an approved supplier credit (E-03-T09): the supplier's bills awaiting payment,
 * oldest due first, each with what it owes and an amount field; the total to apply is checked as it
 * is typed (each amount ≤ the bill's amount due, the total ≤ what the credit has left — the server
 * checks the same, E-03-T06) and **Apply** sends every bill with an amount in one request, so a
 * credit can be split over two bills in one step.
 */
import { Button, Input, Skeleton, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

import { firstError } from "@/documents/recurring/RecurringParts";
import { useFormatMessage } from "@/i18n";

import { supplierCreditsApi, type OpenBill, type SupplierCredit } from "./api";
import { scm } from "./messages";

const cents = (value: string) => Math.round(Number(value || "0") * 100);
const money = (n: number) => (n / 100).toFixed(2);

export function ApplyPanel({
  org,
  credit,
  onApplied,
}: Readonly<{ org: string; credit: SupplierCredit; onApplied: (credit: SupplierCredit) => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [bills, setBills] = useState<OpenBill[] | null>(null);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let current = true;
    void supplierCreditsApi.bills(org, credit.id).then((r) => {
      if (current) setBills(r.status === 200 ? r.body.results : []);
    });
    return () => {
      current = false;
    };
  }, [org, credit.id, credit.version]);

  const left = cents(credit.remaining);
  const total = useMemo(
    () => Object.values(amounts).reduce((sum, value) => sum + cents(value), 0),
    [amounts],
  );
  const overBill = (bills ?? []).find(
    (bill) => cents(amounts[bill.id] ?? "") > cents(bill.amount_due),
  );
  const problem = overBill
    ? fm(scm.applyOverBill, {
        bill: overBill.number,
        owed: formatMoney(overBill.amount_due, { locale }),
      })
    : total > left
      ? fm(scm.applyOverCredit, { left: formatMoney(credit.remaining, { locale }) })
      : null;

  const apply = async () => {
    const applications = (bills ?? [])
      .filter((bill) => cents(amounts[bill.id] ?? "") > 0)
      .map((bill) => ({ bill: bill.id, amount: money(cents(amounts[bill.id] ?? "")) }));
    if (!applications.length || problem || busy) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const result = await supplierCreditsApi.apply(org, credit.id, { applications });
    setBusy(false);
    if (result.status === 200) {
      setAmounts({});
      setNotice(fm(scm.applied, { count: applications.length }));
      onApplied(result.body);
    } else setError(firstError(result.body) ?? fm(scm.failed));
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-apply-panel=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {fm(scm.applyTitle)}
      </h2>
      <p className="text-sm text-fg-muted">{fm(scm.applyHint)}</p>
      <p className="text-sm font-medium text-fg" data-remaining="">
        {fm(scm.remaining, { amount: formatMoney(credit.remaining, { locale }) })}
      </p>
      {bills === null ? (
        <Skeleton className="h-24" />
      ) : bills.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(scm.applyNone)}</p>
      ) : (
        <>
          <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
            <thead>
              <tr className="text-xs text-fg-muted">
                <th scope="col" className="py-1 text-start">
                  {fm(scm.applyBill)}
                </th>
                <th scope="col" className="py-1 text-start">
                  {fm(scm.applyDue)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(scm.applyOwed)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(scm.applyAmount)}
                </th>
              </tr>
            </thead>
            <tbody>
              {bills.map((bill) => (
                <tr key={bill.id} className="border-t border-border" data-open-bill={bill.id}>
                  <td className="py-2">
                    <Link href={bill.url} className="text-fg-link underline">
                      {bill.number}
                    </Link>
                    {bill.supplier_invoice_no ? (
                      <span className="ms-2 text-xs text-fg-muted">{bill.supplier_invoice_no}</span>
                    ) : null}
                  </td>
                  <td className="py-2 tabular-nums">
                    {bill.due_date ? formatDate(bill.due_date, { locale }) : ""}
                  </td>
                  <td className="py-2 text-end tabular-nums">
                    {formatMoney(bill.amount_due, { locale })}
                  </td>
                  <td className="py-2 text-end">
                    <Input
                      inputMode="decimal"
                      className="ms-auto w-32 text-end"
                      aria-label={fm(scm.applyAmountFor, { bill: bill.number })}
                      value={amounts[bill.id] ?? ""}
                      onChange={(e) =>
                        setAmounts((current) => ({ ...current, [bill.id]: e.target.value }))
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <p className="text-sm text-fg tabular-nums" data-apply-total="">
            {fm(scm.applyTotal, { amount: formatMoney(money(total), { locale }) })}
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
              {busy ? fm(scm.busy) : fm(scm.applyButton)}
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
