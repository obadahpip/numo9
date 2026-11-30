"use client";

/**
 * The loan's Schedule tab (FN-02-T15, wireframe FN-02.1).
 *
 * - **Summary tiles** — payment (count, last payment), total interest (total cost), interest this
 *   year (calendar and fiscal year to date), payoff date (interest remaining); each with an
 *   "Explain" disclosure. A line of credit shows its balance instead of a payoff date.
 * - **Version** — the active schedule version with its reason and date (a draft: a live preview).
 * - **Table** — the `DataGrid` (virtualised: 360 rows scroll smoothly; sticky header): number,
 *   date, opening, payment, interest, principal, closing, cumulative interest and status chips —
 *   posted (with its journal), scheduled, skipped — plus extra-payment, final-adjustment and
 *   negative-amortisation chips. Numbers are the API's, formatted for the locale.
 * - **Export** — PDF and XLSX downloads of exactly this schedule.
 *
 * `children` renders under the tiles (the chart, the what-if card and the recalculation actions
 * plug in there: FN-02-T16…T18).
 */
import {
  Badge,
  DataGrid,
  ErrorState,
  Skeleton,
  formatDate,
  formatMoney,
  type DataGridColumn,
  type DataGridLabels,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState, type ReactNode } from "react";

import { useFormatMessage, type FormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import { scheduleApi, scheduleExportUrl, type Schedule, type ScheduleLine } from "./api";
import { sm } from "./messages";

export interface LoanScheduleProps {
  org: string;
  id: string;
  /** Rendered under the tiles with the loaded schedule and a reload callback. */
  children?: (schedule: Schedule, reload: () => void) => ReactNode;
}

function useGridLabels(fm: FormatMessage): DataGridLabels {
  return useMemo(
    () => ({
      grid: fm(sm.grid),
      search: fm(sm.gridSearch),
      columns: fm(sm.gridColumns),
      density: fm(sm.gridDensity),
      comfortable: fm(sm.gridComfortable),
      compact: fm(sm.gridCompact),
      filterAll: fm(sm.gridAll),
      filterChip: (column, value) => fm(sm.gridChip, { column, value }),
      clearFilters: fm(sm.gridClear),
      selectAll: fm(sm.gridSelectAll),
      selectRow: (row) => fm(sm.gridSelectRow, { row }),
      selectedCount: (count) => fm(sm.gridSelected, { count }),
      clearSelection: fm(sm.gridClearSelection),
      resultCount: (shown, total) => fm(sm.gridResults, { shown, total }),
      loading: fm(sm.loading),
    }),
    [fm],
  );
}

function cents(text: string): number {
  return Math.round(Number(text) * 100);
}

function Tile({
  label,
  value,
  detail,
  explain,
  testId,
}: {
  label: string;
  value: string;
  detail: string;
  explain: string;
  testId: string;
}) {
  const fm = useFormatMessage();
  return (
    <div className="rounded-md border border-border bg-surface p-4" data-testid={testId}>
      <p className="text-sm text-fg-muted">{label}</p>
      <p className="text-2xl font-semibold tabular-nums">{value}</p>
      <p className="text-xs text-fg-muted">{detail}</p>
      <details className="mt-2 text-xs">
        <summary className="cursor-pointer text-fg underline">{fm(sm.explain)}</summary>
        <p className="mt-1 text-fg-muted">{explain}</p>
      </details>
    </div>
  );
}

export function ScheduleTiles({ schedule }: { schedule: Schedule }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const money = (value: string | null) =>
    value === null ? "—" : formatMoney(value, { locale, currency: schedule.currency });
  const date = (value: string | null) => (value ? formatDate(value, { locale }) : "—");
  const s = schedule.summary;
  const revolving = schedule.kind === "revolving";
  return (
    <section aria-label={fm(sm.tiles)} className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
      <Tile
        testId="tile-payment"
        label={fm(sm.tilePayment)}
        value={money(revolving ? s.final_payment : s.payment)}
        detail={fm(sm.tilePaymentDetail, { count: s.count, last: money(s.final_payment) })}
        explain={fm(sm.explainPayment)}
      />
      <Tile
        testId="tile-interest"
        label={fm(sm.tileInterest)}
        value={money(s.total_interest)}
        detail={fm(sm.tileInterestDetail, { cost: money(s.total_cost) })}
        explain={fm(sm.explainInterest)}
      />
      <Tile
        testId="tile-ytd"
        label={fm(sm.tileYtd)}
        value={money(s.interest_ytd_calendar)}
        detail={fm(sm.tileYtdDetail, {
          year: s.as_of.slice(0, 4),
          fiscal: money(s.interest_ytd_fiscal),
        })}
        explain={fm(sm.explainYtd)}
      />
      {revolving ? (
        <Tile
          testId="tile-payoff"
          label={fm(sm.tileBalance)}
          value={money(s.balance)}
          detail={fm(sm.notPaidOff)}
          explain={fm(sm.revolving)}
        />
      ) : (
        <Tile
          testId="tile-payoff"
          label={fm(sm.tilePayoff)}
          value={date(s.payoff_date)}
          detail={fm(sm.tilePayoffDetail, { remaining: money(s.interest_remaining) })}
          explain={fm(sm.explainPayoff)}
        />
      )}
    </section>
  );
}

function StatusChip({ line, org }: { line: ScheduleLine; org: string }) {
  const fm = useFormatMessage();
  const tone =
    line.status === "posted" ? "success" : line.status === "skipped" ? "warning" : "neutral";
  return (
    <span className="inline-flex items-center gap-2">
      <Badge tone={tone}>{fm(sm.lineStatus, { status: line.status })}</Badge>
      {line.posted_journal ? (
        <Link
          href={`/o/${org}/accounting/journals/${line.posted_journal.id}`}
          className="text-xs underline"
        >
          {fm(sm.journalLink, { number: line.posted_journal.number })}
        </Link>
      ) : null}
    </span>
  );
}

export function ScheduleTable({ schedule, org }: { schedule: Schedule; org: string }) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const labels = useGridLabels(fm);
  const lines = schedule.lines;
  const regular = schedule.summary.payment;
  const last = lines.at(-1);
  const money = useCallback((value: string) => formatMoney(value, { locale }), [locale]);
  const columns = useMemo<DataGridColumn<ScheduleLine>[]>(() => {
    const amount = (id: keyof ScheduleLine, header: string): DataGridColumn<ScheduleLine> => ({
      id,
      header,
      accessor: (row) => Number(row[id]),
      cell: (row) => money(String(row[id])),
      align: "end",
      searchable: false,
    });
    return [
      { id: "n", header: fm(sm.colNumber), accessor: (r) => r.n, align: "end", width: 56 },
      {
        id: "date",
        header: fm(sm.colDate),
        accessor: (r) => r.date,
        cell: (r) => formatDate(r.date, { locale }),
        width: 130,
      },
      amount("opening", fm(sm.colOpening)),
      {
        ...amount("payment", fm(sm.colPayment)),
        cell: (r) => (
          <span className="inline-flex flex-col items-end">
            <span>{money(r.payment)}</span>
            {Number(r.extra) > 0 ? (
              <Badge tone="info">{fm(sm.extraChip, { amount: money(r.extra) })}</Badge>
            ) : null}
            {schedule.kind === "periodic" &&
            r === last &&
            regular !== null &&
            r.payment !== regular &&
            lines.length > 1 ? (
              <span className="text-xs text-fg-muted">
                {fm(sm.finalChip, {
                  difference: money(((cents(r.payment) - cents(regular)) / 100).toFixed(2)),
                })}
              </span>
            ) : null}
          </span>
        ),
      },
      amount("interest", fm(sm.colInterest)),
      {
        ...amount("principal", fm(sm.colPrincipal)),
        cell: (r) => (
          <span className="inline-flex flex-col items-end">
            <span>{money(r.principal)}</span>
            {r.negative_amortisation ? <Badge tone="warning">{fm(sm.negativeChip)}</Badge> : null}
          </span>
        ),
      },
      amount("closing", fm(sm.colClosing)),
      amount("cumulative_interest", fm(sm.colCumulative)),
      {
        id: "status",
        header: fm(sm.colStatus),
        accessor: (r) => r.status,
        cell: (r) => <StatusChip line={r} org={org} />,
        filterOptions: (["scheduled", "posted", "skipped"] as const).map((status) => ({
          value: status,
          label: fm(sm.lineStatus, { status }),
        })),
        width: 190,
      },
    ];
  }, [fm, locale, money, org, schedule.kind, last, regular, lines.length]);
  return (
    <DataGrid
      data={lines}
      columns={columns}
      getRowId={(row) => String(row.n)}
      getRowLabel={(row) => fm(sm.rowLabel, { n: row.n, date: formatDate(row.date, { locale }) })}
      labels={labels}
      height={480}
      toolbar={<ExportLinks org={org} id={schedule.loan.id} version={schedule.version?.version} />}
    />
  );
}

function ExportLinks({ org, id, version }: { org: string; id: string; version?: number }) {
  const fm = useFormatMessage();
  return (
    <span className="inline-flex gap-3 text-sm">
      <a href={scheduleExportUrl(org, id, "pdf", version)} className="underline" download>
        {fm(sm.exportPdf)}
      </a>
      <a href={scheduleExportUrl(org, id, "xlsx", version)} className="underline" download>
        {fm(sm.exportXlsx)}
      </a>
    </span>
  );
}

export function LoanSchedule({ org, id, children }: LoanScheduleProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [schedule, setSchedule] = useState<Schedule | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  const [attempt, setAttempt] = useState(0);
  const reload = useCallback(() => setAttempt((n) => n + 1), []);

  useEffect(() => {
    let live = true;
    void scheduleApi.get(org, id).then((result) => {
      if (!live) return;
      if (result.status === 200) {
        setSchedule(result.body);
        setFailed(null);
      } else {
        setFailed(typeof result.body?.detail === "string" ? result.body.detail : "");
      }
    });
    return () => {
      live = false;
    };
  }, [org, id, attempt]);

  if (failed !== null)
    return (
      <ErrorState
        title={fm(sm.loadFailed)}
        body={failed || undefined}
        retryLabel={fm(sm.retry)}
        onRetry={reload}
      />
    );
  if (!schedule)
    return (
      <div role="status" aria-label={fm(sm.loading)}>
        <Skeleton className="h-96" />
      </div>
    );
  const version = schedule.version;
  return (
    <div className="flex flex-col gap-4">
      <h2 className="text-lg font-semibold">{fm(sm.title)}</h2>
      <ScheduleTiles schedule={schedule} />
      <p className="text-sm text-fg-muted" data-testid="schedule-version">
        {schedule.kind === "revolving"
          ? fm(sm.revolving)
          : version
            ? fm(sm.version, {
                version: version.version,
                reason: version.reason,
                date: formatDate(version.created_at.slice(0, 10), { locale }),
                count: schedule.versions,
              })
            : fm(sm.preview)}
      </p>
      {schedule.negative_amortisation ? (
        <p role="note" className="rounded-md border border-border bg-surface-muted p-3 text-sm">
          {fm(sm.negativeAmortisation)}
        </p>
      ) : null}
      {children ? children(schedule, reload) : null}
      <ScheduleTable schedule={schedule} org={org} />
    </div>
  );
}
