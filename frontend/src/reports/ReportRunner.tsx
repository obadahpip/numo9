"use client";

/**
 * Report runner (K-01-T13, wireframe 55): a sticky parameter bar built from the report's
 * parameter schema — date range presets (FYE-aware on the server) or custom dates, or a balance
 * date; comparisons (none / N previous periods / prior year, up to 12); the basis chip (the
 * organisation default from tax settings, or the override); the tracking filter — with **Update** (and Enter in any field). Then the report header (K-01-T06)
 * and the results in the design-system `ReportTable` (sticky header and first column, ⤢ drill on
 * each figure, compact view, windowed for long reports; a 12-column comparison scrolls inside the
 * table). The book switch (K-07-T15) sits in the title bar: Accounting · Tax · Side by side runs
 * at once and is remembered per person per report. Export menu: PDF, XLSX (also for Google Sheets), CSV — the same body as the screen.
 * Tax reports (G-05-T10) add the tax period presets (current, last filed), the tie-out card and
 * the flags and document links of their rows (`tax/TaxPanel.tsx`). The aged receivables and
 * payables reports (K-03) add the age-by and bucket fields and the organisation's aging settings
 * (`aging/`). Stock reports (H-07-T15, category inventory) add group by, location, measure and
 * item, the GL tie-out card of the valuation, and show no book or basis label.
 */
import {
  Badge,
  Button,
  cn,
  ErrorState,
  ExplainPanel,
  Input,
  ReportTable,
  Select,
  Skeleton,
  Switch,
  type AppLocale,
  type ReportTableColumn,
  type ReportTableRow,
} from "@numo9/ui";
import Link from "next/link";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from "react";

import { TAX_BOOK_FRAME } from "@/components/TaxBook";
import { useFormatMessage } from "@/i18n";
import { taxSettingsUrl } from "@/tax/settings/links";

import {
  EXPORT_FILES,
  exportUrl,
  reportsApi,
  type ReportBody,
  type ReportRowData,
  type ReportSummary,
} from "./api";
import { AGING_SUMMARIES, AgingBars } from "./aging/AgingBars";
import { BVA_REPORT, BudgetParams, VarianceRule } from "./budgets/BudgetPanel";
import { BookSwitch } from "./BookSwitch";
import { INTEREST_REPORT } from "./finance/api";
import { TaxSuggestionCard } from "./finance/TaxSuggestionCard";
import { BOOK_RECONCILIATION, BookReconciliationPanel } from "./books/BookReconciliationPanel";
import { AGING_REPORTS, AgingSettingsPanel } from "./aging/AgingSettingsPanel";
import { CONTROL_REPORTS, ControlCard } from "./aging/ControlCard";
import {
  INVENTORY_CATEGORY,
  InventoryParams,
  StockTieOutCard,
} from "./inventory/InventoryReportPanel";
import { ivm } from "./inventory/messages";
import { am } from "./aging/messages";
import { TAX_PERIODS, TaxRowsPanel, TieOutCard, TIE_REPORT } from "./tax/TaxPanel";
import { tm } from "./tax/messages";
import {
  basisLabels,
  compareLabels,
  exportLabels,
  presetLabels,
  runner,
  sideBySide,
} from "./messages";

export const PRESETS = [
  "this_month",
  "last_month",
  "this_quarter",
  "last_quarter",
  "this_financial_year",
  "last_financial_year",
  "month_to_date",
  "quarter_to_date",
  "year_to_date",
  "custom",
] as const;
export const MAX_PERIODS = 12;

export type RunParams = Record<string, string>;

export interface DrillTarget {
  row: ReportRowData;
  column: number;
}

/** The query a run sends: a preset replaces the dates unless it is "custom". */
export function runQuery(report: ReportSummary, params: RunParams): RunParams {
  const names = new Set(report.params.map((p) => p.name));
  const query: RunParams = {};
  for (const [key, value] of Object.entries(params)) {
    if (!value) continue;
    if (key === "preset" || key === "layout" || names.has(key)) query[key] = value;
  }
  if (query.preset && query.preset !== "custom") {
    delete query.date_from;
    delete query.date_to;
  }
  if (query.compare === "none") delete query.periods;
  return query;
}

/** Today in the person's time zone, as `YYYY-MM-DD`. */
export function localToday(now: Date = new Date()): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

/**
 * Starting parameters: the schema's defaults, a period report on this financial year; a
 * statement as at a date (the balance sheet, K-02-T13) opens **as at today** — not the end of
 * the last financial year (a Xero gap) — with the date shown in its field.
 */
export function initialParams(
  report: ReportSummary,
  search?: URLSearchParams,
  today: string = localToday(),
): RunParams {
  const params: RunParams = {};
  for (const spec of report.params) {
    if (spec.default !== null && spec.default !== "") params[spec.name] = String(spec.default);
  }
  const names = new Set(report.params.map((p) => p.name));
  if (names.has("date_from") && names.has("date_to")) params.preset = "this_financial_year";
  if (names.has("as_of") && !params.as_of) params.as_of = today;
  // K-07-T15: the book this person last chose on the report, unless the link names one.
  const book = report.params.find((p) => p.name === "book");
  if (book && report.book && book.choices.includes(report.book)) params.book = report.book;
  search?.forEach((value, key) => {
    if (key === "preset" || key === "layout" || names.has(key)) params[key] = value;
  });
  if (params.date_from && params.date_to && !search?.get("preset")) params.preset = "custom";
  return params;
}

/** "1000 · Chequing" → "Chequing" when account codes are hidden (K-02-T13). */
export function withoutCode(label: string): string {
  const at = label.indexOf(" · ");
  return at > 0 ? label.slice(at + 3) : label;
}

/** K-04-T07: a row's assessment (Budget vs actual) as a labelled chip — the word, never colour
 * alone. */
const ASSESSMENT_TONES = {
  favourable: "success",
  unfavourable: "danger",
  on_budget: "neutral",
} as const;

function badgeOf(row: ReportRowData): ReportTableRow["badge"] {
  const drill = row.drill as { assessment?: string; assessment_label?: string } | null;
  const tone = ASSESSMENT_TONES[drill?.assessment as keyof typeof ASSESSMENT_TONES];
  return tone && drill?.assessment_label ? { label: drill.assessment_label, tone } : undefined;
}

export function toTableRows(body: ReportBody, { codes = true } = {}): ReportTableRow[] {
  return [...body.rows, ...body.totals].map((row) => {
    // Side by side (K-07-T16): a figure without a drill column (an adjustment) has no ⤢.
    const perColumn = (row.drill as { columns?: unknown[] } | null)?.columns;
    const noDrill = Array.isArray(perColumn)
      ? perColumn.flatMap((column, index) => (column === null ? [index] : []))
      : undefined;
    return {
      key: row.key,
      label: !codes && row.key.startsWith("account:") ? withoutCode(row.label) : row.label,
      kind: row.kind,
      level: row.level,
      values: row.values,
      drillable: row.drill !== null,
      noDrill: noDrill?.length ? noDrill : undefined,
      notes: row.notes,
      badge: badgeOf(row),
    };
  });
}

const SIDE_PARTS = ["accounting", "adjustments", "tax"] as const;

/**
 * Side by side (K-07-T14/T16): the server's `p0:accounting` · `p0:adjustments` · `p0:tax`
 * columns ("Jan–Dec 2026 · Accounting"…) become Accounting · Adjustments · Tax under a group
 * heading per period; the adjustments column is muted, the tax column carries the tax-book
 * accent. Other reports' columns pass through.
 */
export function toTableColumns(
  body: ReportBody,
  labels: Record<(typeof SIDE_PARTS)[number], string>,
): ReportTableColumn[] {
  return body.columns.map((column) => {
    const part = SIDE_PARTS.find((p) => column.key.endsWith(`:${p}`));
    // K-04-T07: a percentage column (variance %, margin %) prints as a percentage.
    if (!part) return column.key.endsWith("_pct") ? { ...column, format: "percent" } : column;
    const at = column.label.lastIndexOf(" · ");
    return {
      key: column.key,
      label: labels[part],
      group: at > 0 ? column.label.slice(0, at) : column.label,
      tone: part === "adjustments" ? "adjustment" : part === "tax" ? "tax" : undefined,
    };
  });
}

export interface ReportRunnerProps {
  org: string;
  slug: string;
  /** The drill-down drawer (K-01-T14) for a figure. */
  renderDrill?: (target: DrillTarget, body: ReportBody, close: () => void) => ReactNode;
  /** The layout editor panel (K-01-T15). */
  renderLayoutEditor?: (args: {
    report: ReportSummary;
    body: ReportBody;
    params: RunParams;
    close: () => void;
    reload: (layout?: string) => void;
  }) => ReactNode;
}

export function ReportRunner({ org, slug, renderDrill, renderLayoutEditor }: ReportRunnerProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [report, setReport] = useState<ReportSummary | null | undefined>(undefined);
  const [params, setParams] = useState<RunParams>({});
  const [body, setBody] = useState<ReportBody | null>(null);
  const [state, setState] = useState<"idle" | "running" | "failed" | "gated">("idle");
  const [gated, setGated] = useState("");
  const [compact, setCompact] = useState(false);
  const [zeroRows, setZeroRows] = useState(false);
  const [codes, setCodes] = useState(true);
  const [drill, setDrill] = useState<DrillTarget | null>(null);
  const [editing, setEditing] = useState(false);

  const run = useCallback(
    async (definition: ReportSummary, next: RunParams) => {
      setState("running");
      const result = await reportsApi.run(org, definition.slug, runQuery(definition, next));
      if (result.status === 200 && Array.isArray(result.body?.rows)) {
        setBody(result.body);
        setState("idle");
      } else if (result.status === 402) {
        setGated(result.body?.product_name ?? definition.product_name);
        setState("gated");
      } else setState("failed");
    },
    [org],
  );

  useEffect(() => {
    let cancelled = false;
    void reportsApi.catalogue(org).then((result) => {
      if (cancelled) return;
      if (result.status !== 200 || !Array.isArray(result.body?.categories)) {
        setState("failed");
        setReport(null);
        return;
      }
      const found = result.body.categories
        .flatMap((group) => group.reports)
        .find((r) => r.slug === slug || r.id === slug);
      setReport(found ?? null);
      if (found) {
        const start = initialParams(found, new URLSearchParams(window.location.search));
        setParams(start);
        void run(found, start);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [org, slug, run]);

  const names = useMemo(() => new Set(report?.params.map((p) => p.name) ?? []), [report]);
  const set = (name: string, value: string) => setParams((p) => ({ ...p, [name]: value }));
  const submit = (event: FormEvent) => {
    event.preventDefault();
    if (report) void run(report, params);
  };

  if (report === undefined && state !== "failed") {
    return (
      <div className="flex flex-col gap-4" aria-busy="true">
        <Skeleton className="h-8 w-64" />
        <Skeleton className="h-16 w-full" />
        <Skeleton className="h-64 w-full" />
      </div>
    );
  }
  if (!report) {
    return state === "failed" ? (
      <ErrorState
        title={fm(runner.failed)}
        body={fm(runner.failedBody)}
        retryLabel={fm(runner.retry)}
        onRetry={() => window.location.reload()}
      />
    ) : (
      <ExplainPanel
        kind="notFound"
        title={fm(runner.unknown)}
        body={fm(runner.unknownBody)}
        headingLevel={1}
        actions={[
          <Link key="home" href={`/o/${org}/reports`} className="text-sm font-semibold underline">
            {fm(runner.back)}
          </Link>,
        ]}
      />
    );
  }

  const header = body?.header;
  const periodReport = names.has("date_from") && names.has("date_to");
  const query = runQuery(report, params);
  const comparing = names.has("compare") && params.compare && params.compare !== "none";
  const bookChoices = report.params.find((p) => p.name === "book")?.choices ?? [];
  const taxBook = body?.params.book === "tax";

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="flex flex-col gap-1">
          <Link
            href={`/o/${org}/reports`}
            className="text-sm text-fg-muted underline underline-offset-2"
          >
            {fm(runner.back)}
          </Link>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{report.name}</h1>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <details className="relative" data-export-menu="">
            <summary className="inline-flex h-10 cursor-pointer list-none items-center rounded-md border border-border-strong bg-surface px-4 text-sm font-semibold text-fg hover:bg-surface-muted">
              {fm(runner.export)}
            </summary>
            <ul className="absolute end-0 z-30 mt-1 flex min-w-72 flex-col rounded-md border border-border bg-surface p-1 shadow-elevation-2">
              {EXPORT_FILES.map((file) => (
                <li key={file}>
                  <a
                    href={exportUrl(org, report.slug, query, file)}
                    download
                    className="block rounded px-3 py-2 text-sm text-fg hover:bg-surface-muted"
                  >
                    {fm(exportLabels[file]!)}
                  </a>
                </li>
              ))}
            </ul>
          </details>
          {bookChoices.length ? (
            <BookSwitch
              choices={bookChoices}
              value={params.book ?? "accounting"}
              disabled={state === "running"}
              onChange={(book) => {
                const next = { ...params, book };
                setParams(next);
                void reportsApi.setBook(org, report.slug, book);
                void run(report, next);
              }}
            />
          ) : null}
          {renderLayoutEditor ? (
            <Button variant="secondary" onClick={() => setEditing(true)} disabled={!body}>
              {fm(runner.editLayout)}
            </Button>
          ) : null}
        </div>
      </div>

      <form
        onSubmit={submit}
        aria-label={fm(runner.parameters)}
        className="sticky top-[calc(var(--n9-size-top-nav)+0.5rem)] z-30 flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface-subtle p-3"
        data-param-bar=""
      >
        {periodReport ? (
          <>
            <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
              {fm(runner.range)}
              <Select
                aria-label={fm(runner.range)}
                value={params.preset ?? "custom"}
                onValueChange={(value) => set("preset", value)}
                options={PRESETS.map((p) => ({ value: p, label: fm(presetLabels[p]!) }))}
              />
            </label>
            {params.preset === "custom" ? (
              <>
                <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
                  {fm(runner.from)}
                  <Input
                    type="date"
                    value={params.date_from ?? ""}
                    onChange={(e) => set("date_from", e.target.value)}
                  />
                </label>
                <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
                  {fm(runner.to)}
                  <Input
                    type="date"
                    value={params.date_to ?? ""}
                    onChange={(e) => set("date_to", e.target.value)}
                  />
                </label>
              </>
            ) : null}
          </>
        ) : null}
        {report.category === "tax" && names.has("period") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(tm.period)}
            <Select
              aria-label={fm(tm.period)}
              value={params.period || "dates"}
              onValueChange={(value) => set("period", value === "dates" ? "" : value)}
              options={TAX_PERIODS.map((period) => ({
                value: period || "dates",
                label: fm(tm.periodOption, { period: period || "dates" }),
              }))}
            />
          </label>
        ) : null}
        {names.has("as_of") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.asOf)}
            <Input
              type="date"
              value={params.as_of ?? ""}
              onChange={(e) => set("as_of", e.target.value)}
            />
          </label>
        ) : null}
        {names.has("age_by") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(am.ageBy)}
            <Select
              aria-label={fm(am.ageBy)}
              value={params.age_by || "default"}
              onValueChange={(value) => set("age_by", value === "default" ? "" : value)}
              options={["default", "due_date", "invoice_date"].map((b) => ({
                value: b,
                label: fm(am.ageByOption, { basis: b }),
              }))}
            />
          </label>
        ) : null}
        {names.has("buckets") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(am.buckets)}
            <Input
              value={params.buckets ?? ""}
              placeholder={fm(am.bucketsHint)}
              onChange={(e) => set("buckets", e.target.value)}
            />
          </label>
        ) : null}
        {names.has("currency") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(am.currency)}
            <Input
              value={params.currency ?? ""}
              placeholder={fm(am.currencyHint)}
              maxLength={3}
              onChange={(e) => set("currency", e.target.value.toUpperCase())}
            />
          </label>
        ) : null}
        {names.has("budget") ? <BudgetParams org={org} params={params} set={set} /> : null}
        {names.has("compare") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.compare)}
            <Select
              aria-label={fm(runner.compare)}
              value={params.compare ?? "none"}
              onValueChange={(value) => set("compare", value)}
              options={["none", "previous", "prior_year"].map((c) => ({
                value: c,
                label: fm(compareLabels[c]!),
              }))}
            />
          </label>
        ) : null}
        {comparing && names.has("periods") ? (
          <label className="flex w-24 flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.periods)}
            <Input
              type="number"
              min={1}
              max={MAX_PERIODS}
              value={params.periods ?? "1"}
              onChange={(e) => set("periods", e.target.value)}
            />
          </label>
        ) : null}
        {names.has("order") ? (
          // K-02-T11 / T13 (gap-58): the journal report's order and its direction
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.orderBy)}
            <Select
              aria-label={fm(runner.orderBy)}
              value={params.order ?? "number"}
              onValueChange={(value) => set("order", value)}
              options={[
                { value: "number", label: fm(runner.orderNumber) },
                { value: "date", label: fm(runner.orderDate) },
              ]}
            />
          </label>
        ) : null}
        {names.has("direction") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.direction)}
            <Select
              aria-label={fm(runner.direction)}
              value={params.direction ?? "asc"}
              onValueChange={(value) => set("direction", value)}
              options={[
                { value: "asc", label: fm(runner.ascending) },
                { value: "desc", label: fm(runner.descending) },
              ]}
            />
          </label>
        ) : null}
        {names.has("basis") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.basis)}
            <Select
              aria-label={fm(runner.basis)}
              value={params.basis || "default"}
              onValueChange={(value) => set("basis", value === "default" ? "" : value)}
              options={["default", "accrual", "cash"].map((b) => ({
                value: b,
                label: fm(basisLabels[b]!),
              }))}
            />
          </label>
        ) : null}
        {report.category === INVENTORY_CATEGORY ? (
          // H-07-T15: group by, location, measure, item of the stock reports.
          <InventoryParams org={org} report={report} params={params} set={set} />
        ) : null}
        {names.has("tracking") ? (
          <label className="flex flex-col gap-1 text-xs font-semibold text-fg">
            {fm(runner.tracking)}
            <Input
              value={params.tracking ?? ""}
              placeholder={fm(runner.trackingHint)}
              onChange={(e) => set("tracking", e.target.value)}
            />
          </label>
        ) : null}
        <Button type="submit" variant="primary" disabled={state === "running"}>
          {fm(runner.update)}
        </Button>
        <Switch checked={compact} onCheckedChange={setCompact} label={fm(runner.compact)} />
        <Switch checked={zeroRows} onCheckedChange={setZeroRows} label={fm(runner.showZeroRows)} />
        <Switch checked={codes} onCheckedChange={setCodes} label={fm(runner.showCodes)} />
      </form>

      {state === "gated" ? (
        <ExplainPanel
          kind="gated"
          title={fm(runner.gated, { name: report.name, product: gated })}
          body={fm(runner.gatedBody)}
        />
      ) : state === "failed" ? (
        <ErrorState
          title={fm(runner.failed)}
          body={fm(runner.failedBody)}
          retryLabel={fm(runner.retry)}
          onRetry={() => void run(report, params)}
          headingLevel={2}
        />
      ) : null}

      {state === "running" && !body ? (
        <div aria-busy="true" role="status" className="flex flex-col gap-2">
          <span className="sr-only">{fm(runner.running)}</span>
          <Skeleton className="h-64 w-full" />
        </div>
      ) : null}

      {body && header && state !== "gated" ? (
        <section
          className={cn("flex flex-col gap-3", taxBook && TAX_BOOK_FRAME)}
          aria-busy={state === "running"}
          data-report-body=""
          data-book={String(body.params.book ?? "")}
        >
          <header className="flex flex-col gap-0.5" data-report-header="">
            <p className="text-lg font-semibold text-fg">{header.display_name}</p>
            {header.legal_name ? (
              <p className="text-sm text-fg-muted">{header.legal_name}</p>
            ) : null}
            <p className="text-sm text-fg">{header.period_label}</p>
            {header.status_label ? (
              <p className="text-sm font-semibold text-fg">{header.status_label}</p>
            ) : null}
            <div className="mt-1 flex flex-wrap gap-2">
              {header.basis_label && report.category !== INVENTORY_CATEGORY ? (
                <Link
                  href={taxSettingsUrl(org, "tax-basis")}
                  data-tax-settings-link="tax-basis"
                  className="rounded-full"
                >
                  <Badge tone="neutral">{header.basis_label}</Badge>
                </Link>
              ) : null}
              {report.category === INVENTORY_CATEGORY ? (
                // H-07-T15: inventory isn't book-specific — no book label (and no book switch).
                <span className="text-xs text-fg-muted" data-not-book-specific="">
                  {fm(ivm.notBookSpecific)}
                </span>
              ) : (
                /* K-07-T17: the tax book's label carries the accent, as its frame does. */
                <Badge
                  tone={taxBook ? "accent" : "neutral"}
                  data-tax-book-label={taxBook ? "" : undefined}
                >
                  {header.book_label}
                </Badge>
              )}
            </div>
            {(body.alerts ?? [])
              .filter(
                (alert) =>
                  !(report.id === TIE_REPORT && alert.code.startsWith("tax.tie_out")) &&
                  !(CONTROL_REPORTS.has(report.id) && alert.code === "reports.control.difference"),
              )
              .map((alert) => (
                <p
                  key={alert.code + alert.message}
                  role="alert"
                  data-report-alert={alert.code}
                  className={
                    alert.level === "error"
                      ? "mt-2 rounded-md border-2 border-border-danger bg-surface-danger-subtle px-4 py-3 text-sm text-fg"
                      : "mt-2 rounded-md border border-border bg-surface-warning-subtle px-4 py-3 text-sm text-fg"
                  }
                >
                  {alert.message}
                </p>
              ))}
            {body.rows.some((row) => row.key.startsWith("overdraft:")) ? (
              // K-02-T04 / T13: overdrawn bank and cash accounts were moved to liabilities
              <p
                role="note"
                data-reclassification-note=""
                className="mt-2 rounded-md border border-border bg-surface-info-subtle px-4 py-3 text-sm text-fg"
              >
                {fm(runner.reclassified)}
              </p>
            ) : null}
            {body.layout ? (
              <p className="text-xs text-fg-muted">
                {fm(runner.layoutName, { name: body.layout.name, version: body.layout.version })}
                {body.layout.status === "published" ? (
                  <span className="ms-1">{fm(runner.publishedLayout)}</span>
                ) : null}
              </p>
            ) : null}
          </header>
          {report.id === TIE_REPORT ? <TieOutCard body={body} /> : null}
          {report.id === BOOK_RECONCILIATION ? (
            <BookReconciliationPanel org={org} body={body} />
          ) : null}
          {CONTROL_REPORTS.has(report.id) ? <ControlCard org={org} body={body} /> : null}
          {report.id === INTEREST_REPORT &&
          body.params.book &&
          body.params.book !== "accounting" ? (
            // FN-05-T12: the tax-adjustment suggestion of the interest report (wireframe FN-05.3).
            <TaxSuggestionCard
              org={org}
              period={{
                date_from: String(body.params.date_from ?? ""),
                date_to: String(body.params.date_to ?? ""),
              }}
            />
          ) : null}
          {report.category === INVENTORY_CATEGORY ? <StockTieOutCard body={body} /> : null}
          {AGING_REPORTS.has(report.id) ? (
            <AgingSettingsPanel
              org={org}
              onSaved={() => {
                const next = { ...params };
                delete next.buckets;
                delete next.age_by;
                setParams(next);
                void run(report, next);
              }}
            />
          ) : null}
          <ReportTable
            caption={header.title}
            columns={toTableColumns(body, {
              accounting: fm(sideBySide.accounting),
              adjustments: fm(sideBySide.adjustments),
              tax: fm(sideBySide.tax),
            })}
            rows={toTableRows(body, { codes })}
            locale={locale}
            compact={compact}
            showZeroRows={zeroRows}
            labels={{
              drill: (row, column) => fm(runner.drill, { row, column }),
              note: fm(runner.note),
              noActivity: fm(runner.noActivity),
              noActivityCell: fm(runner.noActivityCell),
            }}
            emptyActions={
              <div className="flex flex-wrap items-center gap-3">
                {periodReport && params.preset !== "this_financial_year" ? (
                  <Button
                    size="sm"
                    onClick={() => {
                      const next = { ...params, preset: "this_financial_year" };
                      setParams(next);
                      void run(report, next);
                    }}
                  >
                    {fm(runner.runFinancialYear)}
                  </Button>
                ) : null}
              </div>
            }
            onDrill={
              renderDrill
                ? (row, column) => {
                    const data = [...body.rows, ...body.totals].find((r) => r.key === row.key);
                    if (data) setDrill({ row: data, column });
                  }
                : undefined
            }
            footer={
              body.notes ? (
                <p className="whitespace-pre-line text-sm text-fg-muted" data-footnotes="">
                  {body.notes}
                </p>
              ) : null
            }
          />
          {report.category === "tax" ? <TaxRowsPanel body={body} /> : null}
          {report.id === BVA_REPORT ? <VarianceRule /> : null}
          {AGING_SUMMARIES.has(report.id) ? (
            <AgingBars org={org} reportId={report.id} body={body} />
          ) : null}
        </section>
      ) : null}
      {drill && body && renderDrill ? renderDrill(drill, body, () => setDrill(null)) : null}
      {editing && body && renderLayoutEditor
        ? renderLayoutEditor({
            report,
            body,
            params,
            close: () => setEditing(false),
            reload: (layout) => {
              const next = { ...params };
              if (layout) next.layout = layout;
              setParams(next);
              void run(report, next);
            },
          })
        : null}
    </div>
  );
}
