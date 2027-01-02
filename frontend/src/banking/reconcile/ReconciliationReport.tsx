"use client";

/**
 * Reconciliation report (F-05-T14, wireframe 64): where the account's reconciliation stands on a
 * date (`GET reconcile/report?as_of=`, F-05-T10). Summary — statement balance, reconciled ledger
 * balance (opening reconciled balance + matched ledger lines) and the difference (the chip is
 * green at $0.00); explained by the unreconciled statement lines and the unpresented ledger items
 * (cheques not cashed, deposits in transit), each listed by date with its total; the footnote.
 *
 * **Export equals the screen:** PDF and Excel come from `reconcile/report/export`, which renders
 * these rows — same order, labels and amounts — through the K-01 report exports
 * (`numo9.banking.reconciliation.export`). The report reads only, and works whether
 * reconciliation is on or off.
 */
import {
  Badge,
  Button,
  ErrorState,
  Input,
  Spinner,
  cn,
  formatDate,
  formatMoney,
  type AppLocale,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useEffect, useId, useState, type FormEvent, type ReactNode } from "react";

import { useFormatMessage } from "@/i18n";

import { reconcileApi, reportExportUrl, type ReconciliationReport } from "./api";
import { rp } from "./messages";

const TIME_ZONE = "America/Toronto";

export function ReconciliationReportScreen({ org, account }: { org: string; account: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [asOf, setAsOf] = useState<string | undefined>(undefined);
  const [draft, setDraft] = useState("");
  const [report, setReport] = useState<ReconciliationReport | null>(null);
  const [failed, setFailed] = useState(false);
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    let cancelled = false;
    setReport(null);
    setFailed(false);
    void reconcileApi.report(org, account, asOf).then((result) => {
      if (cancelled) return;
      if (result.status === 200 && result.body.unreconciled_lines) {
        setReport(result.body);
        setDraft(result.body.as_of);
      } else setFailed(true);
    });
    return () => {
      cancelled = true;
    };
  }, [org, account, asOf, attempt]);

  if (failed) {
    return (
      <ErrorState
        title={fm(rp.loadFailed)}
        retryLabel={fm(rp.run)}
        onRetry={() => setAttempt((n) => n + 1)}
        headingLevel={2}
      />
    );
  }
  if (!report) {
    return (
      <p className="flex items-center gap-2 text-sm text-fg-muted" role="status">
        <Spinner /> {fm(rp.loading)}
      </p>
    );
  }

  const money = (value: string) => formatMoney(value, { locale, currency: "CAD" });
  const day = (value: string) => formatDate(value, { locale, timeZone: TIME_ZONE });
  const balanced = /^-?0\.00$/.test(report.difference);
  const unreconciled = report.unreconciled_lines;
  const unpresented = report.unpresented;
  const run = (event: FormEvent) => {
    event.preventDefault();
    setAsOf(draft || undefined);
  };

  return (
    <div className="flex flex-col gap-6" data-reconciliation-report="">
      <nav aria-label={fm(rp.back)} className="text-sm">
        {report.enabled ? (
          <Link href={`/o/${org}/banking/${account}/reconcile`} className="underline">
            {fm(rp.back)}
          </Link>
        ) : (
          <Link href={`/o/${org}/banking/${account}`} className="underline">
            {fm(rp.backToAccount)}
          </Link>
        )}
      </nav>
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-1">
          <h1 className="page-title">{fm(rp.title, { name: report.bank_account.name })}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">
            {[
              fm(rp.asAt, { date: day(report.as_of) }),
              report.statement_balance_source === "statement"
                ? fm(rp.sourceStatement, { date: day(report.as_of) })
                : fm(rp.sourceLines),
            ].join(" · ")}
          </p>
        </div>
        <div className="flex flex-wrap items-end gap-3 print:hidden">
          <form className="flex items-end gap-2" onSubmit={run}>
            <div className="flex flex-col gap-1">
              <label htmlFor={`${ids}-as-of`} className="text-xs font-medium text-fg-muted">
                {fm(rp.asOf)}
              </label>
              <Input
                id={`${ids}-as-of`}
                type="date"
                value={draft}
                onChange={(event) => setDraft(event.target.value)}
              />
            </div>
            <Button type="submit" variant="secondary">
              {fm(rp.run)}
            </Button>
          </form>
          <div role="group" aria-label={fm(rp.export)} className="flex gap-2">
            <a
              href={reportExportUrl(org, account, "pdf", report.as_of)}
              download
              className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
              data-export="pdf"
            >
              {fm(rp.exportPdf)}
            </a>
            <a
              href={reportExportUrl(org, account, "xlsx", report.as_of)}
              download
              className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm text-fg bg-surface hover:border-tone-line hover:bg-surface-muted"
              data-export="xlsx"
            >
              {fm(rp.exportXlsx)}
            </a>
            <Button variant="ghost" onClick={() => window.print()}>
              {fm(rp.print)}
            </Button>
          </div>
        </div>
      </header>

      <section aria-labelledby={`${ids}-summary`} className="flex flex-col gap-2">
        <div className="flex flex-wrap items-center gap-3">
          <h2 id={`${ids}-summary`} className="text-lg font-semibold">
            {fm(rp.summary)}
          </h2>
          <Badge tone={balanced ? "success" : "warning"} data-difference-chip="">
            {fm(rp.differenceChip, { amount: money(report.difference) })}
          </Badge>
        </div>
        <dl className="grid max-w-xl grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm" data-summary="">
          <Figure label={fm(rp.statementBalance)} value={money(report.statement_balance)} />
          <Figure label={fm(rp.reconciledBalance)} value={money(report.reconciled_balance)} />
          <Figure label={fm(rp.difference)} value={money(report.difference)} total />
        </dl>
      </section>

      <section aria-labelledby={`${ids}-explained`} className="flex flex-col gap-2">
        <h2 id={`${ids}-explained`} className="text-lg font-semibold">
          {fm(rp.explained)}
        </h2>
        <dl
          className="grid max-w-xl grid-cols-[1fr_auto] gap-x-6 gap-y-1 text-sm"
          data-explained=""
        >
          <Figure
            label={fm(rp.unreconciledCount, { count: unreconciled.count })}
            value={money(unreconciled.total)}
          />
          <Figure
            label={fm(rp.unpresentedCount, { count: unpresented.count })}
            value={money(unpresented.total)}
          />
          <Figure label={fm(rp.ledgerBalance)} value={money(report.ledger_balance)} />
        </dl>
      </section>

      <Items
        title={fm(rp.unreconciled)}
        columns={[fm(rp.colDate), fm(rp.colDescription)]}
        rows={unreconciled.results.map((line) => ({
          key: line.id,
          cells: [day(line.date), line.description || line.payee],
          amount: money(line.amount),
        }))}
        total={{ label: fm(rp.unreconciledTotal), amount: money(unreconciled.total) }}
        data="unreconciled"
      />
      <Items
        title={fm(rp.unpresented)}
        columns={[fm(rp.colDate), fm(rp.colJournal), fm(rp.colDescription)]}
        rows={unpresented.results.map((item) => ({
          key: item.ref,
          cells: [
            day(item.date),
            <Link
              key="journal"
              href={`/o/${org}/accounting/journals/${item.journal.id}`}
              className="underline"
            >
              {item.journal.number}
            </Link>,
            [item.contact, item.description].filter(Boolean).join(" · "),
          ],
          amount: money(item.amount),
        }))}
        total={{ label: fm(rp.unpresentedTotal), amount: money(unpresented.total) }}
        data="unpresented"
      />

      <footer className="flex flex-col gap-1 text-xs text-fg-muted" data-footnote="">
        <p>{fm(rp.progress, { done: report.progress.reconciled, total: report.progress.total })}</p>
        {report.opening_date ? (
          <p>
            {fm(rp.opening, {
              amount: money(report.opening_balance),
              date: day(report.opening_date),
            })}
          </p>
        ) : null}
        <p>{fm(rp.footnote)}</p>
      </footer>
    </div>
  );
}

function Figure({ label, value, total }: { label: string; value: string; total?: boolean }) {
  return (
    <>
      <dt className={cn(total && "border-t border-border pt-1 font-semibold")}>{label}</dt>
      <dd
        className={cn(
          "text-end tabular-nums",
          total && "border-t border-border pt-1 font-semibold",
        )}
      >
        {value}
      </dd>
    </>
  );
}

function Items({
  title,
  columns,
  rows,
  total,
  data,
}: {
  title: string;
  columns: string[];
  rows: { key: string; cells: ReactNode[]; amount: string }[];
  total: { label: string; amount: string };
  data: string;
}) {
  const fm = useFormatMessage();
  return (
    <section className="flex flex-col gap-2">
      <h2 className="text-lg font-semibold">{title}</h2>
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full max-w-4xl text-sm" aria-label={title} data-items={data}>
          <thead className="text-xs text-fg-muted">
            <tr className="border-b border-border">
              {columns.map((column) => (
                <th key={column} className="py-2 pe-4 text-start font-medium">
                  {column}
                </th>
              ))}
              <th className="py-2 text-end font-medium">{fm(rp.colAmount)}</th>
            </tr>
          </thead>
          <tbody>
            {rows.length === 0 ? (
              <tr>
                <td colSpan={columns.length + 1} className="py-2 text-fg-muted">
                  {fm(rp.none)}
                </td>
              </tr>
            ) : (
              rows.map((row) => (
                <tr key={row.key} className="border-b border-border">
                  {row.cells.map((cell, i) => (
                    <td key={i} className="py-2 pe-4">
                      {cell}
                    </td>
                  ))}
                  <td className="py-2 text-end tabular-nums">{row.amount}</td>
                </tr>
              ))
            )}
          </tbody>
          <tfoot>
            <tr className="font-semibold">
              <td colSpan={columns.length} className="pt-2">
                {total.label}
              </td>
              <td className="pt-2 text-end tabular-nums">{total.amount}</td>
            </tr>
          </tfoot>
        </table>
      </div>
    </section>
  );
}
