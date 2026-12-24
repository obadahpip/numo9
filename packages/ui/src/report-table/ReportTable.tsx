"use client";

/**
 * Report table (K-01-T13): the results grid of every report — a sticky header row and a sticky
 * first column (the row labels), sections, plain rows, totals and text blocks, a ⤢ drill button on
 * every figure a row can drill into, a compact density, and **windowed rendering** for long
 * reports (only the rows in view, plus a margin, are in the DOM; the scroll height is kept by
 * spacer rows). Wide reports (12 comparison columns) scroll inside the table, never the page.
 *
 * Zero rendering (K-01-T16) — a report never prints "–":
 * - no row with a figure (an empty P&L): the **"No activity in this period"** hint, with the
 *   caller's actions (run the financial year, enter opening balances), above the totals;
 * - a plain row whose every figure is empty or zero is hidden unless **showZeroRows**;
 * - an empty cell of a row that has figures elsewhere says "No activity" (muted);
 * - an empty total prints $0.00.
 */
import { useCallback, useEffect, useMemo, useRef, useState, type ReactNode } from "react";

import { formatMoney, formatNumber, type AppLocale } from "../format";
import { cn } from "../primitives/cn";

export type ReportRowKind = "section" | "row" | "total" | "text";

export interface ReportTableColumn {
  key: string;
  label: string;
  /**
   * A group heading shared by adjacent columns (K-07-T16, side by side: the period over its
   * Accounting · Adjustments · Tax columns): a second header row spans each run of one group.
   */
  group?: string;
  /**
   * K-07-T16/T17: `adjustment` — a book-tax difference column (muted, italic figures); `tax` —
   * a tax-book column (the tax accent border at its start).
   */
  tone?: "adjustment" | "tax";
  /** `percent` prints the figure as `-1.6 %` (K-04-T07: variance %); `number` as a plain
   * quantity (`12.5`); money by default. */
  format?: "money" | "percent" | "number";
  /** False: total rows leave this column empty (a rate, a next payment), never $0.00. */
  totals?: boolean;
}

/**
 * A word shown after a row's label (K-04-T07: Favourable / Unfavourable / On budget): the text
 * carries the meaning, the tone only repeats it (never colour alone).
 */
export interface ReportRowBadge {
  label: string;
  tone: "success" | "danger" | "neutral";
}

export interface ReportTableRow {
  key: string;
  label: string;
  kind: ReportRowKind;
  level?: number;
  /** Decimal strings, one per column; `null` = empty cell. */
  values: (string | null)[];
  /** The row can drill into its figures (K-01-T05). */
  drillable?: boolean;
  /** Columns (by index) whose figure has no drill — side by side, the adjustments (K-07-T16). */
  noDrill?: readonly number[];
  /** Cell notes by column key ("" = the whole row), shown as a marker with the text. */
  notes?: Record<string, string>;
  badge?: ReportRowBadge;
}

export interface ReportTableLabels {
  /** Accessible name of a drill button: "Show the lines of {row}, {column}". */
  drill: (row: string, column: string) => string;
  /** Prefix read before a cell note. */
  note: string;
  /** The hint of a report with no activity: "No activity in this period". */
  noActivity: string;
  /** An empty cell: "No activity". */
  noActivityCell: string;
}

const ZERO = /^-?0*(\.0*)?$/;

const BADGE_TONES: Record<ReportRowBadge["tone"], string> = {
  success: "border-fg-success text-fg-success",
  danger: "border-border-danger text-fg-danger",
  neutral: "border-border text-fg",
};
const BADGE_ICONS: Record<ReportRowBadge["tone"], string> = {
  success: "▲",
  danger: "▼",
  neutral: "=",
};

/** K-07-T16/T17: the look of an adjustments or a tax-book column. */
function toneClass(tone: ReportTableColumn["tone"]): string | false {
  if (tone === "adjustment") return "bg-surface-subtle italic text-fg-muted";
  if (tone === "tax") return "border-s-2 border-s-border-accent";
  return false;
}

/** Runs of adjacent columns of one group: the side-by-side header row (none without groups). */
export function columnGroups(
  columns: readonly ReportTableColumn[],
): { label: string; span: number }[] | null {
  if (!columns.some((column) => column.group)) return null;
  const out: { label: string; span: number }[] = [];
  for (const column of columns) {
    const label = column.group ?? "";
    const last = out.at(-1);
    if (last && last.label === label) last.span += 1;
    else out.push({ label, span: 1 });
  }
  return out;
}

/** A figure that counts as activity: present and not zero. */
export function hasActivity(value: string | null | undefined): boolean {
  return value !== null && value !== undefined && value !== "" && !ZERO.test(value.trim());
}

/**
 * The rows to show under the zero rules: plain rows with no activity in any column are hidden
 * unless `showZeroRows`; sections, totals and text blocks stay.
 */
export function visibleRows(rows: ReportTableRow[], showZeroRows = false): ReportTableRow[] {
  if (showZeroRows) return rows;
  return rows.filter((row) => row.kind !== "row" || row.values.some(hasActivity));
}

/** No plain row has activity: the report shows the no-activity hint. */
export function isEmptyReport(rows: ReportTableRow[]): boolean {
  return !rows.some((row) => row.kind === "row" && row.values.some(hasActivity));
}

export interface ReportTableProps {
  caption: string;
  columns: ReportTableColumn[];
  rows: ReportTableRow[];
  locale: AppLocale;
  labels: ReportTableLabels;
  onDrill?: (row: ReportTableRow, column: number) => void;
  compact?: boolean;
  /** Negative figures in parentheses (financial statements). */
  accounting?: boolean;
  /** Rows above this count are windowed. */
  windowAbove?: number;
  /** Height of the scrolling area when windowed (px). */
  maxHeight?: number;
  className?: string;
  /** Rendered under the table (footnotes). */
  footer?: ReactNode;
  /** Show plain rows with no activity in any column (K-01-T16). */
  showZeroRows?: boolean;
  /** Actions under the no-activity hint (run the financial year, opening balances). */
  emptyActions?: ReactNode;
}

export const WINDOW_ABOVE = 200;
const ROW_HEIGHT = { comfortable: 40, compact: 30 } as const;
const OVERSCAN = 20;

function DrillIcon() {
  return (
    <svg viewBox="0 0 16 16" className="size-3.5" aria-hidden="true">
      <path
        d="M9.5 2.5h4v4M13.5 2.5 8.5 7.5M6.5 13.5h-4v-4M2.5 13.5l5-5"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
    </svg>
  );
}

/** The rows to render for a scroll position: `[first, last)` with overscan. */
export function visibleWindow(
  count: number,
  scrollTop: number,
  viewport: number,
  rowHeight: number,
  overscan = OVERSCAN,
): [number, number] {
  const first = Math.min(count, Math.max(0, Math.floor(scrollTop / rowHeight) - overscan));
  const last = Math.min(count, Math.ceil((scrollTop + viewport) / rowHeight) + overscan);
  return [first, Math.max(first, last)];
}

export function ReportTable({
  caption,
  columns,
  rows: all,
  locale,
  labels,
  onDrill,
  compact = false,
  accounting = false,
  windowAbove = WINDOW_ABOVE,
  maxHeight = 640,
  className,
  footer,
  showZeroRows = false,
  emptyActions,
}: ReportTableProps) {
  const scroller = useRef<HTMLDivElement>(null);
  const empty = isEmptyReport(all);
  const rows = useMemo(
    () => (empty ? all.filter((r) => r.kind !== "row") : visibleRows(all, showZeroRows)),
    [all, empty, showZeroRows],
  );
  const [scrollTop, setScrollTop] = useState(0);
  const windowed = rows.length > windowAbove;
  const rowHeight = compact ? ROW_HEIGHT.compact : ROW_HEIGHT.comfortable;
  const [first, last] = useMemo(
    () =>
      windowed ? visibleWindow(rows.length, scrollTop, maxHeight, rowHeight) : [0, rows.length],
    [windowed, rows.length, scrollTop, maxHeight, rowHeight],
  );
  const onScroll = useCallback(() => {
    if (windowed && scroller.current) setScrollTop(scroller.current.scrollTop);
  }, [windowed]);
  useEffect(() => {
    if (!windowed) setScrollTop(0);
  }, [windowed]);

  const money = (value: string) => formatMoney(value, { locale, accounting });
  const cell = compact ? "px-3 py-1" : "px-3 py-2";
  const groups = useMemo(() => columnGroups(columns), [columns]);
  const shown = rows.slice(first, last);

  return (
    <div className={cn("flex flex-col gap-2", className)}>
      {empty ? (
        <div
          role="status"
          className="flex flex-col items-start gap-2 rounded-lg border border-border bg-surface-subtle p-4"
          data-no-activity=""
        >
          <p className="text-sm font-semibold text-fg">{labels.noActivity}</p>
          {emptyActions}
        </div>
      ) : null}
      <div
        ref={scroller}
        onScroll={onScroll}
        className="relative max-w-full overflow-auto rounded-lg border border-border bg-surface"
        style={windowed ? { maxHeight } : undefined}
        data-report-table=""
        data-windowed={windowed ? "" : undefined}
        tabIndex={0}
        role="region"
        aria-label={caption}
      >
        <table className="w-full border-separate border-spacing-0 text-sm">
          <caption className="sr-only">{caption}</caption>
          <thead>
            {groups ? (
              <tr data-column-groups="">
                <td className="sticky start-0 top-0 z-20 border-b border-border bg-surface-muted" />
                {groups.map((group, index) => (
                  <th
                    key={`${group.label}-${index}`}
                    scope="colgroup"
                    colSpan={group.span}
                    className={cn(
                      "top-0 whitespace-nowrap border-b border-s border-border bg-surface-muted text-center font-semibold text-fg",
                      cell,
                    )}
                  >
                    {group.label}
                  </th>
                ))}
              </tr>
            ) : null}
            <tr>
              <th
                scope="col"
                className={cn(
                  "sticky start-0 top-0 z-20 min-w-56 border-b border-border bg-surface-muted text-start font-semibold text-fg",
                  cell,
                )}
              >
                <span className="sr-only">{caption}</span>
              </th>
              {columns.map((column) => (
                <th
                  key={column.key}
                  scope="col"
                  data-tone={column.tone}
                  className={cn(
                    "sticky top-0 z-10 min-w-32 whitespace-nowrap border-b border-border bg-surface-muted text-end font-semibold text-fg",
                    cell,
                    toneClass(column.tone),
                  )}
                >
                  {column.label}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {first > 0 ? (
              <tr aria-hidden="true" style={{ height: first * rowHeight }} data-spacer="" />
            ) : null}
            {shown.map((row) => {
              const strong = row.kind === "section" || row.kind === "total";
              const rowNote = row.notes?.[""];
              return (
                <tr
                  key={row.key}
                  data-row={row.key}
                  data-kind={row.kind}
                  className={cn("group", row.kind === "total" && "bg-surface-muted/60")}
                  style={windowed ? { height: rowHeight } : undefined}
                >
                  <th
                    scope="row"
                    colSpan={row.kind === "text" ? columns.length + 1 : undefined}
                    className={cn(
                      "sticky start-0 z-[5] border-b border-border bg-surface text-start font-normal text-fg",
                      cell,
                      strong && "font-semibold",
                      row.kind === "total" && "border-t border-t-border-strong bg-surface-muted",
                      row.kind === "text" && "whitespace-pre-line italic text-fg-muted",
                    )}
                    style={{ paddingInlineStart: `${0.75 + (row.level ?? 0) * 1.25}rem` }}
                  >
                    {row.label}
                    {row.badge ? (
                      <span
                        className={cn(
                          "ms-2 inline-flex items-center gap-1 rounded-full border px-2 text-xs font-semibold",
                          BADGE_TONES[row.badge.tone],
                        )}
                        data-badge={row.badge.tone}
                      >
                        <span aria-hidden="true">{BADGE_ICONS[row.badge.tone]}</span>
                        {row.badge.label}
                      </span>
                    ) : null}
                    {rowNote ? (
                      <span className="ms-2 text-xs text-fg-muted" data-note="">
                        <span className="sr-only">{labels.note} </span>
                        {rowNote}
                      </span>
                    ) : null}
                  </th>
                  {row.kind === "text"
                    ? null
                    : columns.map((column, index) => {
                        const raw = row.values[index] ?? null;
                        // An empty total is a zero total: $0.00, never blank or "–".
                        const value =
                          raw === null && row.kind === "total" && column.totals !== false
                            ? "0.00"
                            : raw;
                        // Only a money column says "No activity"; a rate or a quantity stays blank.
                        const blank =
                          value === null &&
                          row.kind === "row" &&
                          (column.format ?? "money") === "money";
                        const note = row.notes?.[column.key];
                        return (
                          <td
                            key={column.key}
                            className={cn(
                              "whitespace-nowrap border-b border-border text-end tabular-nums text-fg",
                              cell,
                              strong && "font-semibold",
                              row.kind === "total" && "border-t border-t-border-strong",
                              toneClass(column.tone),
                            )}
                            data-column={column.key}
                            data-tone={column.tone}
                          >
                            <span className="inline-flex items-center justify-end gap-1">
                              {value !== null &&
                              row.drillable &&
                              onDrill &&
                              !row.noDrill?.includes(index) ? (
                                <button
                                  type="button"
                                  className="inline-flex size-6 items-center justify-center rounded text-fg-muted opacity-0 hover:bg-surface-muted focus-visible:opacity-100 group-hover:opacity-100"
                                  aria-label={labels.drill(row.label, column.label)}
                                  onClick={() => onDrill(row, index)}
                                >
                                  <DrillIcon />
                                </button>
                              ) : null}
                              {value !== null ? (
                                <span>
                                  {column.format === "percent"
                                    ? `${formatNumber(value, { locale, maximumFractionDigits: 2 })} %`
                                    : column.format === "number"
                                      ? formatNumber(value, { locale, maximumFractionDigits: 4 })
                                      : money(value)}
                                </span>
                              ) : blank ? (
                                <span
                                  className="text-xs font-normal text-fg-muted"
                                  data-no-activity-cell=""
                                >
                                  {labels.noActivityCell}
                                </span>
                              ) : null}
                            </span>
                            {note ? (
                              <span
                                className="block text-xs font-normal text-fg-muted"
                                data-note=""
                              >
                                <span className="sr-only">{labels.note} </span>
                                {note}
                              </span>
                            ) : null}
                          </td>
                        );
                      })}
                </tr>
              );
            })}
            {last < rows.length ? (
              <tr
                aria-hidden="true"
                style={{ height: (rows.length - last) * rowHeight }}
                data-spacer=""
              />
            ) : null}
          </tbody>
        </table>
      </div>
      {footer}
    </div>
  );
}
