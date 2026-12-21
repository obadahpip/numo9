"use client";

/**
 * The apply panel of an approved credit — a customer credit note (D-06-T09) or a supplier credit
 * (E-03-T09): the contact's documents awaiting payment, oldest due first, each with what it owes
 * and an amount field. The total to apply is checked as it is typed (each amount ≤ the document's
 * amount due, the total ≤ what the credit has left — the server checks the same) and **Apply**
 * sends every document with an amount in one request, so a credit is split over two documents in
 * one step. The words come from the caller (invoices or bills); the rules are the same.
 */
import { Button, Input, Skeleton, formatDate, formatMoney, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useId, useMemo, useState } from "react";

/** A document the credit can be applied to. */
export interface OpenDocument {
  id: string;
  number: string;
  /** Shown beside the number (the supplier's invoice number, the reference). */
  secondary?: string;
  due_date: string | null;
  amount_due: string;
  url: string;
}

export interface ApplyCreditLabels {
  title: string;
  hint: string;
  none: string;
  document: string;
  due: string;
  owed: string;
  amount: string;
  amountFor: (number: string) => string;
  total: (amount: string) => string;
  overDocument: (number: string, owed: string) => string;
  overCredit: (left: string) => string;
  remaining: (amount: string) => string;
  button: string;
  busy: string;
  applied: (count: number) => string;
}

const cents = (value: string) => Math.round(Number(value || "0") * 100);
const money = (n: number) => (n / 100).toFixed(2);

export function ApplyCreditPanel({
  remaining,
  load,
  apply,
  labels,
}: Readonly<{
  /** What the credit has left. */
  remaining: string;
  /** The open documents; a new function (the credit changed) loads them again — memoise it. */
  load: () => Promise<OpenDocument[]>;
  /** Apply; the error to show, or null when done. */
  apply: (applications: { id: string; amount: string }[]) => Promise<string | null>;
  labels: ApplyCreditLabels;
}>) {
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [rows, setRows] = useState<OpenDocument[] | null>(null);
  const [amounts, setAmounts] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState("");

  useEffect(() => {
    let current = true;
    void load()
      .then((found) => current && setRows(found))
      .catch(() => current && setRows([]));
    return () => {
      current = false;
    };
  }, [load]);

  const left = cents(remaining);
  const total = useMemo(
    () => Object.values(amounts).reduce((sum, value) => sum + cents(value), 0),
    [amounts],
  );
  const over = (rows ?? []).find((row) => cents(amounts[row.id] ?? "") > cents(row.amount_due));
  const problem = over
    ? labels.overDocument(over.number, formatMoney(over.amount_due, { locale }))
    : total > left
      ? labels.overCredit(formatMoney(remaining, { locale }))
      : null;

  const submit = async () => {
    const applications = (rows ?? [])
      .filter((row) => cents(amounts[row.id] ?? "") > 0)
      .map((row) => ({ id: row.id, amount: money(cents(amounts[row.id] ?? "")) }));
    if (!applications.length || problem || busy) return;
    setBusy(true);
    setError(null);
    setNotice("");
    const failed = await apply(applications);
    setBusy(false);
    if (failed === null) {
      setAmounts({});
      setNotice(labels.applied(applications.length));
    } else setError(failed);
  };

  return (
    <section
      aria-labelledby={`${ids}-title`}
      className="flex flex-col gap-3 rounded-md border border-border p-4"
      data-apply-panel=""
    >
      <h2 id={`${ids}-title`} className="text-base font-semibold text-fg">
        {labels.title}
      </h2>
      <p className="text-sm text-fg-muted">{labels.hint}</p>
      <p className="text-sm font-medium text-fg" data-remaining="">
        {labels.remaining(formatMoney(remaining, { locale }))}
      </p>
      {rows === null ? (
        <Skeleton className="h-24" />
      ) : rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{labels.none}</p>
      ) : (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" aria-labelledby={`${ids}-title`}>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="py-1 text-start">
                    {labels.document}
                  </th>
                  <th scope="col" className="py-1 text-start">
                    {labels.due}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {labels.owed}
                  </th>
                  <th scope="col" className="py-1 text-end">
                    {labels.amount}
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr key={row.id} className="border-t border-border" data-open-document={row.id}>
                    <td className="py-2">
                      <Link href={row.url} className="text-fg-link underline">
                        {row.number}
                      </Link>
                      {row.secondary ? (
                        <span className="ms-2 text-xs text-fg-muted">{row.secondary}</span>
                      ) : null}
                    </td>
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
                        aria-label={labels.amountFor(row.number)}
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
            {labels.total(formatMoney(money(total), { locale }))}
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
              onClick={() => void submit()}
            >
              {busy ? labels.busy : labels.button}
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
