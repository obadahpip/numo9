"use client";

/**
 * Tax-purpose statements (K-08-T12), `/o/:org/reports/tax-statements/:kind/:year` — wireframes
 * K-08.1 … K-08.4 (k08-380 … k08-383).
 *
 * The income statement or the balance sheet for tax purposes of one tax year, from the **tax
 * book** (K-07 accent frame and "Tax book" label): the year (previous / next), the view switch
 * **Tax / Side by side** (kept in the URL as `?view=side_by_side`), the banners the server raised
 * (out of date with a link to recompute in Corporate tax, draft estimate, no computation, UCC not
 * in a pool, loss year, a line that doesn't reconcile), the statement — a line with an adjustment
 * opens (▸ / ▾) to its **explanation rows**: the reason's label, the Schedule 1 line, the
 * plain-language sentence, the amount and the journals behind it — and the **income-tax line**
 * with its info popover (the computation summary and a link to the G-08 computation). The
 * balance sheet adds the book value → UCC reconciliation and the loss carry-forward disclosure.
 * Export PDF / XLSX (K-08-T13) download exactly what the view shows.
 * Nothing is computed here: the screen shows what the server returned. A 402 shows the gated
 * panel (Tax).
 */
import {
  Badge,
  Button,
  ChevronDownIcon,
  ErrorState,
  SkeletonTable,
  type FeatureDecision,
} from "@numo9/ui";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { TAX_BOOK_ROW, TaxBookFrame } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";
import { journalUrl } from "@/tax/corporate/api";
import { useDay, useMoney } from "@/tax/corporate/Waterfall";

import {
  statementExportUrl,
  statementUrl,
  taxStatementsApi,
  type Explanation,
  type StatementAlert,
  type StatementKind,
  type StatementView,
  type TaxLine,
  type TaxStatementBody,
} from "./api";
import { taxStatementMessages as m } from "./messages";

const ALERT_STYLES: Record<StatementAlert["level"], string> = {
  error: "border-border-danger bg-surface-danger text-fg-danger",
  warning: "border-border-warning bg-surface-warning",
  info: "border-border bg-surface-muted",
};

function StatementNotice({
  alert,
  org,
  body,
}: {
  alert: StatementAlert;
  org: string;
  body: TaxStatementBody;
}) {
  const fm = useFormatMessage();
  const loud = alert.level === "error" || alert.code === "tax_statements.stale";
  const link =
    alert.code === "tax_statements.stale" || alert.code === "tax_statements.draft_estimate"
      ? { href: `/o/${org}/${body.links.computation}`, label: fm(m.recompute) }
      : alert.code === "tax_statements.no_computation"
        ? { href: `/o/${org}/${body.links.computation}`, label: fm(m.compute) }
        : alert.code === "tax_statements.ucc_difference" ||
            alert.code === "tax_statements.no_cca_claim"
          ? { href: `/o/${org}/${body.links.cca}`, label: fm(m.openCca) }
          : null;
  return (
    <div
      role={loud ? "alert" : "status"}
      data-testid={`banner-${alert.code}`}
      className={`flex flex-wrap items-center justify-between gap-3 rounded-md border p-3 ${ALERT_STYLES[alert.level]}`}
    >
      <span>{alert.message}</span>
      {link ? (
        <Link className="font-semibold underline" href={link.href}>
          {link.label}
        </Link>
      ) : null}
    </div>
  );
}

function TaxPopover({
  line,
  org,
  href,
  onClose,
}: {
  line: TaxLine;
  org: string;
  href: string;
  onClose: () => void;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const negate = (amount: string) =>
    amount === "0.00" ? amount : amount.startsWith("-") ? amount.slice(1) : `-${amount}`;
  const chip =
    line.status === "confirmed"
      ? { tone: "success" as const, text: fm(m.statusConfirmed, { version: line.version ?? 0 }) }
      : line.status === "draft"
        ? { tone: "warning" as const, text: fm(m.statusDraft, { version: line.version ?? 0 }) }
        : { tone: "neutral" as const, text: fm(m.statusNone) };
  const rows: [string, string, boolean?][] = [];
  if (line.status !== "none") {
    rows.push([fm(m.netIncomeForTax), line.net_income_for_tax ?? "0.00"]);
    if (line.loss_applied !== "0.00") rows.push([fm(m.lossApplied), negate(line.loss_applied)]);
    rows.push([fm(m.taxableIncome), line.taxable_income, true]);
    const small = line.federal.small_business;
    const general = line.federal.general;
    if (small?.tax && small.tax !== "0.00")
      rows.push([fm(m.federalSmall, { rate: small.rate ?? "" }), small.tax]);
    if (general?.tax && general.tax !== "0.00")
      rows.push([fm(m.federalGeneral, { rate: general.rate ?? "" }), general.tax]);
    for (const province of line.provinces) {
      rows.push([
        fm(m.province, { province: province.province, percent: province.percent }),
        province.total,
      ]);
    }
    rows.push([fm(m.totalTax), line.amount, true]);
    rows.push([fm(m.paid), negate(line.paid)]);
    rows.push([
      line.current_tax_payable.startsWith("-")
        ? fm(m.refund)
        : fm(m.owing, { date: line.due_date ? day(line.due_date) : "—" }),
      line.current_tax_payable,
      true,
    ]);
  }
  return (
    <section
      id="tax-popover"
      role="dialog"
      aria-modal="false"
      aria-labelledby="tax-popover-title"
      data-testid="tax-popover"
      className="flex w-full max-w-md flex-col gap-3 rounded-lg border border-border bg-surface p-4 shadow-elevation-3"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 id="tax-popover-title" className="text-base font-bold">
          {fm(m.popoverTitle, { year: line.tax_year })}
        </h2>
        <Badge tone={chip.tone}>{chip.text}</Badge>
      </div>
      {rows.length > 0 ? (
        <dl className="text-sm">
          {rows.map(([label, value, strong]) => (
            <div
              key={label}
              className={`flex justify-between gap-4 py-0.5 ${strong ? "font-bold" : ""}`}
            >
              <dt>{label}</dt>
              <dd className="tabular-nums">{money(value)}</dd>
            </div>
          ))}
        </dl>
      ) : null}
      <span className="flex items-center justify-between gap-3">
        <Link className="font-semibold underline" href={`/o/${org}/${href}`}>
          {fm(m.openComputation)}
        </Link>
        <Button size="sm" variant="secondary" onClick={onClose}>
          {fm(m.close)}
        </Button>
      </span>
    </section>
  );
}

function ExplanationRows({
  entries,
  body,
  org,
  width,
  rowKey,
}: {
  entries: Explanation[];
  body: TaxStatementBody;
  org: string;
  width: number;
  rowKey: string;
}) {
  const fm = useFormatMessage();
  const money = useMoney();
  const groups = new Map((body.adjustments ?? []).map((group) => [group.key, group]));
  return (
    <>
      {entries.map((entry) => {
        const journals = groups.get(entry.category)?.journals ?? [];
        return (
          <tr
            key={`${rowKey}:${entry.category}`}
            data-testid={`explain-${rowKey}-${entry.category}`}
            className="bg-surface-muted text-sm"
          >
            <td colSpan={width + 1} className="px-3 py-2 ps-10">
              <span className="flex flex-wrap items-baseline justify-between gap-3">
                <span>
                  <strong>{entry.label}</strong>
                  {entry.schedule1_line ? (
                    <span> {fm(m.line, { number: entry.schedule1_line })}</span>
                  ) : null}
                  {entry.text ? <span> {fm(m.sentence, { text: entry.text })}</span> : null}
                  {journals.map((journal) => (
                    <Link
                      key={journal.entry}
                      className="ms-2 underline"
                      href={journalUrl(org, journal.entry)}
                    >
                      {fm(m.journal, { number: String(journal.number ?? "") })}
                    </Link>
                  ))}
                </span>
                <span className="font-semibold tabular-nums">{money(entry.amount)}</span>
              </span>
            </td>
          </tr>
        );
      })}
    </>
  );
}

function StatementTable({ body, org }: { body: TaxStatementBody; org: string }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const [open, setOpen] = useState<Set<string>>(new Set());
  const [popover, setPopover] = useState(false);
  const width = body.columns.length;
  const toggle = (key: string) =>
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  const taxColumn = body.columns.findIndex((column) => column.key === "tax");
  return (
    <div className="flex flex-col gap-3">
      <div className="relative overflow-x-auto" data-table-scroll="">
        <table className="w-full border-collapse text-sm" data-testid="tax-statement">
          <caption className="sr-only">{body.header.title}</caption>
          <thead>
            <tr className="border-b border-border">
              <th scope="col" className="px-3 py-2 text-start">
                {fm(m.account)}
              </th>
              {body.columns.map((column, index) => (
                <th
                  key={column.key}
                  scope="col"
                  className={`px-3 py-2 text-end ${index === taxColumn && width > 1 ? TAX_BOOK_ROW : ""}`}
                >
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {body.rows.map((row) => {
              if (row.kind === "section") {
                return (
                  <tr key={row.key}>
                    <th
                      scope="rowgroup"
                      colSpan={width + 1}
                      className="px-3 pb-1 pt-4 text-start font-bold"
                      style={{ paddingInlineStart: `${0.75 + row.level}rem` }}
                    >
                      {row.label}
                    </th>
                  </tr>
                );
              }
              const entries = body.explanations[row.key] ?? [];
              const expandable = entries.length > 0 && row.key !== "income_tax";
              const isOpen = open.has(row.key);
              const strong = row.kind === "total";
              return (
                <Fragment key={row.key}>
                  <tr
                    data-testid={`row-${row.key}`}
                    className={`border-b border-border ${row.key === "income_tax" ? "bg-surface-warning" : ""}`}
                  >
                    <th
                      scope="row"
                      className={`px-3 py-1.5 text-start ${strong ? "font-bold" : "font-normal"}`}
                      style={{ paddingInlineStart: `${0.75 + row.level}rem` }}
                    >
                      <span className="flex items-center gap-2">
                        {expandable ? (
                          <button
                            type="button"
                            aria-expanded={isOpen}
                            aria-label={fm(m.expand, { line: row.label })}
                            onClick={() => toggle(row.key)}
                            className="rounded px-1 hover:bg-surface-muted"
                          >
                            <span
                              aria-hidden="true"
                              className={`inline-block transition-transform ${isOpen ? "" : "-rotate-90"}`}
                            >
                              <ChevronDownIcon />
                            </span>
                          </button>
                        ) : null}
                        <span>{row.label}</span>
                        {row.key === "income_tax" ? (
                          <button
                            type="button"
                            aria-label={fm(m.taxInfo)}
                            aria-expanded={popover}
                            aria-controls="tax-popover"
                            onClick={() => setPopover((value) => !value)}
                            className="rounded-full px-1 hover:bg-surface-muted"
                          >
                            <span aria-hidden="true">{fm(m.infoMark)}</span>
                          </button>
                        ) : null}
                      </span>
                    </th>
                    {row.values.map((value, index) => (
                      <td
                        key={index}
                        className={`px-3 py-1.5 text-end tabular-nums ${strong ? "font-bold" : ""} ${index === taxColumn && width > 1 ? TAX_BOOK_ROW : ""}`}
                      >
                        {value === null ? "" : money(value)}
                      </td>
                    ))}
                  </tr>
                  {expandable && isOpen ? (
                    <ExplanationRows
                      entries={entries}
                      body={body}
                      org={org}
                      width={width}
                      rowKey={row.key}
                    />
                  ) : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
      </div>
      {popover ? (
        <TaxPopover
          line={body.tax_line}
          org={org}
          href={body.links.computation}
          onClose={() => setPopover(false)}
        />
      ) : null}
    </div>
  );
}

function UccBlock({ body }: { body: TaxStatementBody }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const rec = body.ucc_reconciliation;
  if (!rec) return null;
  const lines: [string, string, boolean][] = [
    [fm(m.uccNbv), rec.accounting_nbv, false],
    [fm(m.uccAmortization), rec.book_amortization_removed, false],
    [fm(m.uccCca), rec.cca_claimed, false],
    [fm(m.uccCarrying), rec.tax_carrying_amount, true],
    [fm(m.uccTotal), rec.ucc_total, true],
    [fm(m.uccDifference), rec.difference, true],
  ];
  return (
    <section
      aria-labelledby="ucc-title"
      className="flex flex-col gap-2 rounded-md border border-border p-4"
      data-testid="ucc-reconciliation"
    >
      <h2 id="ucc-title" className="text-base font-bold">
        {fm(m.uccTitle)}
      </h2>
      <dl className="text-sm">
        {lines.map(([label, value, strong]) => (
          <div key={label} className={`flex justify-between py-0.5 ${strong ? "font-bold" : ""}`}>
            <dt>{label}</dt>
            <dd className="tabular-nums">{money(value)}</dd>
          </div>
        ))}
      </dl>
    </section>
  );
}

function LossBlock({ body }: { body: TaxStatementBody }) {
  const fm = useFormatMessage();
  const money = useMoney();
  const day = useDay();
  const block = body.loss_carry_forward;
  return (
    <section
      aria-labelledby="loss-title"
      className="flex flex-col gap-2 rounded-md border border-border p-4"
      data-testid="loss-carry-forward"
    >
      <h2 id="loss-title" className="text-base font-bold">
        {fm(m.lossTitle)}
      </h2>
      {block.rows.length === 0 ? (
        <p className="text-sm">{fm(m.lossNone)}</p>
      ) : (
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border">
                <th scope="col" className="py-1 text-start">
                  {fm(m.lossYear)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(m.lossCreated)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(m.lossApplied2)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(m.lossRemaining)}
                </th>
                <th scope="col" className="py-1 text-end">
                  {fm(m.lossExpires)}
                </th>
              </tr>
            </thead>
            <tbody>
              {block.rows.map((row) => (
                <tr key={row.loss_year} className="border-b border-border">
                  <th scope="row" className="py-1 text-start font-normal">
                    {row.pending ? fm(m.lossPending, { year: row.loss_year }) : row.loss_year}
                  </th>
                  <td className="py-1 text-end tabular-nums">{money(row.created)}</td>
                  <td className="py-1 text-end tabular-nums">{money(row.applied)}</td>
                  <td className="py-1 text-end tabular-nums">{money(row.remaining)}</td>
                  <td className="py-1 text-end">{row.expires}</td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr className="font-bold">
                <th scope="row" colSpan={3} className="py-1 text-start">
                  {fm(m.lossAvailable, { date: day(body.tax_year.end) })}
                </th>
                <td className="py-1 text-end tabular-nums" data-testid="loss-available">
                  {money(block.available)}
                </td>
                <td />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
    </section>
  );
}

export function TaxStatements({
  org,
  kind,
  year,
  initialView = "tax",
}: {
  org: string;
  kind: StatementKind;
  year: number;
  initialView?: StatementView;
}) {
  const fm = useFormatMessage();
  const day = useDay();
  const [view, setView] = useState<StatementView>(initialView);
  const [data, setData] = useState<TaxStatementBody | null>(null);
  const [failed, setFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);

  const load = useCallback(async () => {
    setFailed(false);
    const result = await taxStatementsApi.get(org, kind, year, view);
    if (result.status === 402) {
      setGated(decisionFromError(result.body));
      return;
    }
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setData(result.body);
  }, [org, kind, year, view]);

  useEffect(() => {
    setData(null);
    void load();
  }, [load]);

  function choose(next: StatementView) {
    setView(next);
    if (typeof window !== "undefined") {
      window.history.replaceState(null, "", statementUrl(org, kind, year, next));
    }
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (failed) {
    return <ErrorState title={fm(m.failed)} retryLabel={fm(m.retry)} onRetry={() => void load()} />;
  }
  const baseTitle = fm(kind === "income-statement" ? m.incomeTitle : m.balanceTitle);
  const title = view === "side_by_side" ? fm(m.sideTitle, { title: baseTitle }) : baseTitle;
  const other: StatementKind = kind === "income-statement" ? "balance-sheet" : "income-statement";
  const line = data?.tax_line;
  return (
    <TaxBookFrame active>
      <div className="flex flex-col gap-5">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex flex-col gap-1">
            <h1 className="page-title">{title}</h1>
            {data ? (
              <>
                <p className="text-sm">
                  {fm(m.year, {
                    year,
                    start: day(data.tax_year.start),
                    end: day(data.tax_year.end),
                    days: data.tax_year.days,
                  })}
                </p>
                <p className="text-sm text-fg-muted">
                  {[data.header.display_name, data.header.period_label, data.header.book_label]
                    .filter(Boolean)
                    .join(" · ")}
                </p>
              </>
            ) : null}
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <Link className="underline" href={statementUrl(org, kind, year - 1, view)}>
              {fm(m.previousYear)}
            </Link>
            <Link className="underline" href={statementUrl(org, kind, year + 1, view)}>
              {fm(m.nextYear)}
            </Link>
            <div role="group" aria-label={fm(m.view)} className="flex">
              {(["tax", "side_by_side"] as const).map((option) => (
                <Button
                  key={option}
                  size="sm"
                  variant={view === option ? "chosen" : "secondary"}
                  aria-pressed={view === option}
                  onClick={() => choose(option)}
                >
                  {fm(option === "tax" ? m.viewTax : m.viewSide)}
                </Button>
              ))}
            </div>
            <Link className="underline" href={statementUrl(org, other, year, view)}>
              {fm(kind === "income-statement" ? m.otherBalance : m.otherIncome)}
            </Link>
            {(["pdf", "xlsx"] as const).map((file) => (
              <a
                key={file}
                className="n9-press rounded-[0.8125rem] border border-border px-3 py-1 text-sm font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
                href={statementExportUrl(org, kind, year, view, file)}
                download
              >
                {fm(m.export, { file: file.toUpperCase() })}
              </a>
            ))}
          </div>
        </div>
        {!data ? (
          <div aria-busy="true">
            <p className="sr-only" role="status">
              {fm(m.loading)}
            </p>
            <SkeletonTable rows={10} columns={2} />
          </div>
        ) : (
          <>
            <div className="flex flex-col gap-2" data-testid="tax-banners">
              {data.alerts.map((alert) => (
                <StatementNotice
                  key={alert.code + alert.message}
                  alert={alert}
                  org={org}
                  body={data}
                />
              ))}
              {data.tax_year.is_short ? (
                <p role="status" className="rounded-md border border-border p-3 text-sm">
                  {fm(m.shortYear, { days: data.tax_year.days })}
                </p>
              ) : null}
            </div>
            <div className="grid gap-6 xl:grid-cols-[1fr_24rem]">
              <StatementTable key={view} body={data} org={org} />
              {kind === "balance-sheet" ? (
                <div className="flex flex-col gap-4">
                  <UccBlock body={data} />
                  <LossBlock body={data} />
                </div>
              ) : null}
            </div>
            {view === "side_by_side" && data.reconciled ? (
              <p role="status" className="text-sm font-semibold text-fg-success">
                {fm(m.reconciled)}
              </p>
            ) : null}
            <div className="flex flex-col gap-1 text-sm text-fg-muted">
              {line?.status === "confirmed" && line.confirmed_at ? (
                <p>
                  {fm(m.confirmedBy, {
                    name: line.confirmed_by ?? "—",
                    date: day(line.confirmed_at),
                    version: line.version ?? 0,
                  })}
                </p>
              ) : null}
              <p>{fm(m.disclaimer)}</p>
            </div>
          </>
        )}
      </div>
    </TaxBookFrame>
  );
}
