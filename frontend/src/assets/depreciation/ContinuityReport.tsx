"use client";

/**
 * Fixed asset continuity (I-02-T13), `/o/:org/accounting/fixed-assets/continuity` — wireframe I-02.3.
 *
 * From / To dates (defaults from the API: the fiscal year start → the last month end), the cost
 * roll-forward (opening, additions, disposals, closing) and the accumulated-amortization
 * roll-forward (opening, charge, disposals, closing) with the NBV, by asset type; each type
 * expands to its assets; a totals row. The strip under the table says whether the closing columns
 * tie to the GL (✓ / ✕ and words, never colour alone) and links the register reconciliation when
 * they don't. PDF and XLSX are the K-01 report engine's exports of the report
 * `fixed-asset-continuity` for the same dates — the same figures as the screen.
 */
import {
  Button,
  ChevronDownIcon,
  ErrorState,
  Input,
  SkeletonTable,
  formatDate,
  formatMoney,
  type AppLocale,
  type FeatureDecision,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { Fragment, useCallback, useEffect, useState } from "react";

import { GatedPanel, decisionFromError } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { exportUrl } from "@/reports/api";

import { depreciationApi, depreciationRunsUrl, type Continuity, type Roll } from "./api";
import { continuityMessages as m } from "./continuityMessages";

export const CONTINUITY_REPORT = "fixed-asset-continuity";

const COLUMNS: (keyof Roll)[] = [
  "opening_cost",
  "additions",
  "cost_disposals",
  "closing_cost",
  "opening_accum",
  "charge",
  "accum_disposals",
  "closing_accum",
  "nbv",
];

export function continuityExportUrl(org: string, report: Continuity, file: "pdf" | "xlsx"): string {
  return exportUrl(
    org,
    CONTINUITY_REPORT,
    { date_from: report.date_from, date_to: report.date_to },
    file,
  );
}

function Cells({ roll, money }: { roll: Roll; money: (value: string) => string }) {
  return (
    <>
      {COLUMNS.map((key) => (
        <td key={key} className="text-end tabular-nums">
          {money(roll[key])}
        </td>
      ))}
    </>
  );
}

export function ContinuityReport({ org }: { org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = useCallback(
    (value: string) => formatMoney(value, { locale, currency: "CAD" }),
    [locale],
  );
  const day = useCallback((iso: string) => formatDate(iso, { locale }), [locale]);
  const [report, setReport] = useState<Continuity | null>(null);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [failed, setFailed] = useState(false);
  const [gated, setGated] = useState<FeatureDecision | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<ReadonlySet<string>>(new Set());

  const load = useCallback(
    async (dateFrom?: string, dateTo?: string) => {
      setFailed(false);
      setError(null);
      const result = await depreciationApi.continuity(org, dateFrom, dateTo);
      if (result.status === 402) {
        setGated(decisionFromError(result.body));
        return;
      }
      if (result.status === 400) {
        const first = Object.values(result.body).find(Array.isArray) as string[] | undefined;
        setError(first?.[0] ?? fm(m.failed));
        return;
      }
      if (result.status !== 200) {
        setFailed(true);
        return;
      }
      setReport(result.body);
      setFrom(result.body.date_from);
      setTo(result.body.date_to);
    },
    [org, fm],
  );

  useEffect(() => {
    void load();
  }, [load]);

  function toggle(id: string) {
    setOpen((current) => {
      const next = new Set(current);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  if (gated) return <GatedPanel decision={gated} headingLevel={1} />;
  if (failed) {
    return (
      <ErrorState title={fm(m.failed)} retryLabel={fm(m.run)} onRetry={() => void load(from, to)} />
    );
  }
  if (!report) {
    return (
      <div aria-busy="true">
        <p className="sr-only" role="status">
          {fm(m.loading)}
        </p>
        <SkeletonTable rows={5} columns={10} />
      </div>
    );
  }

  const headings: [keyof Roll, string][] = [
    ["opening_cost", fm(m.openingCost)],
    ["additions", fm(m.additions)],
    ["cost_disposals", fm(m.disposals)],
    ["closing_cost", fm(m.closingCost)],
    ["opening_accum", fm(m.openingAccum)],
    ["charge", fm(m.charge)],
    ["accum_disposals", fm(m.disposals)],
    ["closing_accum", fm(m.closingAccum)],
    ["nbv", fm(m.nbv)],
  ];

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <h1 className="page-title">{fm(m.title)}</h1>
        <Link className="underline" href={depreciationRunsUrl(org)}>
          {fm(m.runs)}
        </Link>
      </header>
      <form
        className="flex flex-wrap items-end gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          void load(from, to);
        }}
      >
        <label className="flex flex-col gap-1">
          <span className="text-sm font-semibold">{fm(m.from)}</span>
          <Input type="date" value={from} onChange={(event) => setFrom(event.target.value)} />
        </label>
        <label className="flex flex-col gap-1">
          <span className="text-sm font-semibold">{fm(m.to)}</span>
          <Input type="date" value={to} onChange={(event) => setTo(event.target.value)} />
        </label>
        <Button type="submit" variant="secondary">
          {fm(m.run)}
        </Button>
        <span className="ms-auto flex gap-2">
          <a
            className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
            href={continuityExportUrl(org, report, "pdf")}
            download
          >
            {fm(m.pdf)}
          </a>
          <a
            className="n9-press rounded-[0.8125rem] border border-border px-4 py-2 font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
            href={continuityExportUrl(org, report, "xlsx")}
            download
          >
            {fm(m.xlsx)}
          </a>
        </span>
      </form>
      {error ? (
        <p role="alert" className="text-fg-danger">
          {error}
        </p>
      ) : null}
      {report.rows.length === 0 ? (
        <p role="status" className="n9-none" data-size="page">
          {fm(m.empty, { date: day(report.date_to) })}
        </p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm" data-testid="continuity">
            <caption className="sr-only">{fm(m.title)}</caption>
            <thead>
              <tr className="text-fg-muted">
                <td />
                <th scope="colgroup" colSpan={4} className="text-center">
                  {fm(m.cost)}
                </th>
                <th scope="colgroup" colSpan={4} className="text-center">
                  {fm(m.accumulated)}
                </th>
                <td />
              </tr>
              <tr className="text-fg-muted">
                <th scope="col" className="text-start">
                  {fm(m.colType)}
                </th>
                {headings.map(([key, label]) => (
                  <th key={key} scope="col" className="text-end">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {report.rows.map((row) => {
                const expanded = open.has(row.asset_type_id);
                return (
                  <Fragment key={row.asset_type_id}>
                    <tr className="border-t border-border" data-type-row={row.asset_type}>
                      <th scope="row" className="text-start">
                        <button
                          type="button"
                          className={expanded ? "me-2 inline-flex" : "me-2 inline-flex -rotate-90"}
                          aria-expanded={expanded}
                          aria-label={fm(expanded ? m.collapse : m.expand, {
                            type: row.asset_type,
                          })}
                          onClick={() => toggle(row.asset_type_id)}
                        >
                          <ChevronDownIcon />
                        </button>
                        {row.asset_type}
                      </th>
                      <Cells roll={row} money={money} />
                    </tr>
                    {expanded
                      ? row.assets.map((asset) => (
                          <tr
                            key={asset.id}
                            className="text-fg-muted"
                            data-asset-row={asset.number}
                          >
                            <th scope="row" className="ps-6 text-start font-normal">
                              {fm(m.assetLabel, { number: asset.number, name: asset.name })}
                            </th>
                            <Cells roll={asset} money={money} />
                          </tr>
                        ))
                      : null}
                  </Fragment>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="border-t-2 border-border font-bold" data-testid="continuity-total">
                <th scope="row" className="text-start">
                  {fm(m.total)}
                </th>
                <Cells roll={report.totals} money={money} />
              </tr>
            </tfoot>
          </table>
        </div>
      )}
      <p
        role="status"
        data-testid="continuity-gl"
        className={
          report.ties
            ? "rounded-md bg-surface-success p-3 text-fg-success"
            : "rounded-md bg-surface-danger p-3 text-fg-danger"
        }
      >
        {fm(report.ties ? m.ties : m.differs, {
          date: day(report.date_to),
          cost: money(report.gl_cost),
          accum: money(report.gl_accum),
        })}
        {report.ties ? null : (
          <Link className="ms-2 underline" href={`/o/${org}/assets?reconcile=${report.date_to}`}>
            {fm(m.reconcile)}
          </Link>
        )}
      </p>
    </div>
  );
}
