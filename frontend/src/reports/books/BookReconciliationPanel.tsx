"use client";

/**
 * Book Reconciliation screen (K-07-T19, wireframe K-07 "book reconciliation"): above the report's
 * account table, a summary card — Accounting NI · Adjustments · Tax NI · Difference, with ✓ when
 * the difference is 0.00 — then the Schedule 1-style reconciliation (accounting NI, additions,
 * deductions by category, tax NI) and the drill-down: each account with a difference opens the
 * journals behind it (accounting-only and tax-only lines, their Schedule 1 category), each a link
 * to the journal. Reads `GET reports/book-reconciliation` for the run's dates.
 */
import { formatDate, formatMoney, type AppLocale, type IsoDate } from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { Fragment, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { journalHref } from "../aging/ControlCard";
import type { ReportBody } from "../api";
import { booksApi, type BookAccountRow, type BookReconciliation, type ScheduleLine } from "./api";
import { bm } from "./messages";

export const BOOK_RECONCILIATION = "book_reconciliation";

export function BookReconciliationPanel({ org, body }: { org: string; body: ReportBody }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [data, setData] = useState<BookReconciliation | null | "failed">(null);
  const dateFrom = String(body.params.date_from ?? "");
  const dateTo = String(body.params.date_to ?? "");

  useEffect(() => {
    let current = true;
    setData(null);
    booksApi
      .reconciliation(org, { date_from: dateFrom, date_to: dateTo })
      .then((result) => {
        if (current) setData(result.status === 200 ? result.body : "failed");
      })
      .catch(() => current && setData("failed"));
    return () => {
      current = false;
    };
  }, [org, dateFrom, dateTo]);

  const money = (amount: string) => formatMoney(amount, { locale });
  if (data === "failed") {
    return (
      <p role="alert" className="text-sm text-fg-danger">
        {fm(bm.failed)}
      </p>
    );
  }
  if (!data) return <div aria-busy="true" className="h-24 rounded-lg bg-surface-muted" />;
  const { summary, schedule1 } = data;
  const tiles: [string, string][] = [
    [fm(bm.accountingNi), summary.accounting_net_income],
    [fm(bm.adjustments), summary.adjustments],
    [fm(bm.taxNi), summary.tax_net_income],
  ];

  return (
    <div className="flex flex-col gap-4" data-book-reconciliation="">
      <section
        aria-labelledby="books-summary-title"
        data-summary={summary.reconciled ? "reconciled" : "difference"}
        className={
          summary.reconciled
            ? "rounded-lg border-2 border-border-success bg-surface-success-subtle p-4"
            : "rounded-lg border-2 border-border-danger bg-surface-danger-subtle p-4"
        }
      >
        <h2 id="books-summary-title" className="text-base font-semibold text-fg">
          {fm(bm.summary)}
        </h2>
        <dl className="mt-2 grid grid-cols-2 gap-3 md:grid-cols-4">
          {tiles.map(([label, amount]) => (
            <div key={label} className="flex flex-col">
              <dt className="text-xs text-fg-muted">{label}</dt>
              <dd className="text-lg font-semibold tabular-nums text-fg">{money(amount)}</dd>
            </div>
          ))}
          <div className="flex flex-col" data-difference={summary.difference}>
            <dt className="text-xs text-fg-muted">{fm(bm.difference)}</dt>
            <dd className="text-lg font-semibold tabular-nums text-fg">
              {summary.reconciled
                ? fm(bm.differenceOk, { amount: money(summary.difference) })
                : money(summary.difference)}
            </dd>
          </div>
        </dl>
        <p className="mt-2 text-sm text-fg" role="status">
          {summary.reconciled
            ? fm(bm.reconciled)
            : fm(bm.notReconciled, { amount: money(summary.difference) })}
        </p>
      </section>

      <section aria-labelledby="books-schedule-title" className="flex flex-col gap-2">
        <h2 id="books-schedule-title" className="text-base font-semibold text-fg">
          {fm(bm.schedule)}
        </h2>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full max-w-2xl text-sm" data-schedule1="">
            <tbody>
              <tr className="border-b border-border">
                <th scope="row" className="py-1 text-start font-semibold">
                  {fm(bm.accountingNi)}
                </th>
                <td className="py-1 text-end tabular-nums">
                  {money(schedule1.accounting_net_income)}
                </td>
              </tr>
              {scheduleRows(
                "additions",
                fm(bm.additions),
                schedule1.additions,
                schedule1.total_additions,
              )}
              {scheduleRows(
                "deductions",
                fm(bm.deductions),
                schedule1.deductions,
                schedule1.total_deductions,
              )}
              <tr className="border-t border-border-strong font-semibold">
                <th scope="row" className="py-1 text-start">
                  {fm(bm.taxNi)}
                </th>
                <td className="py-1 text-end tabular-nums">{money(schedule1.tax_net_income)}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </section>

      <section aria-labelledby="books-accounts-title" className="flex flex-col gap-2">
        <h2 id="books-accounts-title" className="text-base font-semibold text-fg">
          {fm(bm.byAccount)}
        </h2>
        {data.accounts.length ? (
          <ul className="flex flex-col gap-2" data-book-accounts="">
            {data.accounts.map((row) => accountDrill(row))}
          </ul>
        ) : (
          <p className="text-sm text-fg-muted">{fm(bm.noDifferences)}</p>
        )}
      </section>
    </div>
  );

  function scheduleRows(key: string, title: string, lines: ScheduleLine[], total: string) {
    return (
      <Fragment key={key}>
        <tr>
          <th scope="rowgroup" colSpan={2} className="pt-2 text-start text-xs text-fg-muted">
            {title}
          </th>
        </tr>
        {lines.length ? (
          lines.map((line) => (
            <tr key={line.key} data-schedule-line={line.key}>
              <th scope="row" className="py-1 ps-4 text-start font-normal">
                {line.schedule1_line
                  ? fm(bm.line, { label: line.label, line: line.schedule1_line })
                  : line.label}
              </th>
              <td className="py-1 text-end tabular-nums">{money(line.amount)}</td>
            </tr>
          ))
        ) : (
          <tr>
            <td colSpan={2} className="py-1 ps-4 text-fg-muted">
              {fm(bm.none)}
            </td>
          </tr>
        )}
        {lines.length > 1 ? (
          <tr>
            <td />
            <td className="py-1 text-end font-semibold tabular-nums">{money(total)}</td>
          </tr>
        ) : null}
      </Fragment>
    );
  }

  function accountDrill(row: BookAccountRow) {
    return (
      <li
        key={row.account.id}
        className="rounded-md border border-border"
        data-book-account={row.account.code}
      >
        <details>
          <summary className="flex cursor-pointer flex-wrap items-baseline justify-between gap-2 px-3 py-2">
            <span className="font-semibold text-fg">
              {fm(bm.account, { code: row.account.code, name: row.account.name })}
            </span>
            <span className="text-xs tabular-nums text-fg-muted">
              {fm(bm.accountFigures, {
                accounting: money(row.accounting),
                accountingOnly: money(row.accounting_only),
                taxOnly: money(row.tax_only),
                tax: money(row.tax),
              })}
            </span>
          </summary>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm">
              <caption className="sr-only">{fm(bm.journals)}</caption>
              <thead>
                <tr className="text-xs text-fg-muted">
                  <th scope="col" className="px-3 py-1 text-start">
                    {fm(bm.colJournal)}
                  </th>
                  <th scope="col" className="px-3 py-1 text-start">
                    {fm(bm.colDate)}
                  </th>
                  <th scope="col" className="px-3 py-1 text-start">
                    {fm(bm.colBook)}
                  </th>
                  <th scope="col" className="px-3 py-1 text-start">
                    {fm(bm.colCategory)}
                  </th>
                  <th scope="col" className="px-3 py-1 text-end">
                    {fm(bm.colAmount)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {row.causes.map((cause) => (
                  <tr key={`${cause.entry}-${cause.book}-${cause.category?.key ?? ""}`}>
                    <td className="px-3 py-1">
                      <Link
                        href={journalHref(org, cause.entry)}
                        className="text-fg-accent underline"
                      >
                        {cause.number ?? fm(bm.draftJournal)}
                      </Link>
                      {cause.narration ? (
                        <span className="ms-2 text-fg-muted">{cause.narration}</span>
                      ) : null}
                    </td>
                    <td className="px-3 py-1">{formatDate(cause.date as IsoDate, { locale })}</td>
                    <td className="px-3 py-1">{fm(bm.bookName, { book: cause.book })}</td>
                    <td className="px-3 py-1">{cause.category?.name ?? ""}</td>
                    <td className="px-3 py-1 text-end tabular-nums">{money(cause.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </details>
      </li>
    );
  }
}
