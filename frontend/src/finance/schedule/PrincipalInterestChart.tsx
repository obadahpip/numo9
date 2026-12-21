"use client";

/**
 * Principal vs interest (FN-02-T16, wireframe FN-02.2): a stacked area of each payment's
 * principal (solid) and interest (hatched as well as coloured — never colour alone), with a
 * **Chart / Table** switch remembered per person. The table alternative has the same numbers:
 * interest and principal by year, and by payment when expanded.
 *
 * Keyboard: the chart is focusable; ←/→ move between payments (Home/End: first/last) and the
 * readout announces the payment number and date, interest, principal and balance after.
 */
import { formatDate, formatMoney } from "@numo9/ui";
import { useLocale } from "next-intl";
import { useEffect, useId, useMemo, useState, type KeyboardEvent } from "react";

import { useFormatMessage } from "@/i18n";
import type { AppLocale } from "@/i18n/locales";

import type { ScheduleLine } from "./api";
import { cm } from "./chartMessages";

export const VIEW_KEY = "numo9.finance.schedule.chartView";
type View = "chart" | "table";

const WIDTH = 720;
const HEIGHT = 220;
const PAD = { top: 12, right: 12, bottom: 28, left: 64 };

export interface YearRow {
  year: string;
  payments: number;
  interest: number; // cents
  principal: number; // cents
}

function cents(text: string): number {
  return Math.round(Number(text) * 100);
}

function asText(value: number): string {
  const sign = value < 0 ? "-" : "";
  const abs = Math.abs(value);
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** Interest and principal of the lines by calendar year (exact cents). */
export function byYear(lines: readonly ScheduleLine[]): YearRow[] {
  const rows = new Map<string, YearRow>();
  for (const line of lines) {
    const year = line.date.slice(0, 4);
    const row = rows.get(year) ?? { year, payments: 0, interest: 0, principal: 0 };
    row.payments += 1;
    row.interest += cents(line.interest);
    row.principal += cents(line.principal);
    rows.set(year, row);
  }
  return [...rows.values()];
}

function readView(): View {
  if (typeof window === "undefined") return "chart";
  try {
    return window.localStorage.getItem(VIEW_KEY) === "table" ? "table" : "chart";
  } catch {
    return "chart";
  }
}

export interface PrincipalInterestChartProps {
  lines: readonly ScheduleLine[];
  currency: string;
}

export function PrincipalInterestChart({ lines, currency }: PrincipalInterestChartProps) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [view, setView] = useState<View>("chart");
  const [focus, setFocus] = useState(0);
  useEffect(() => setView(readView()), []);
  const choose = (next: View) => {
    setView(next);
    try {
      window.localStorage.setItem(VIEW_KEY, next);
    } catch {
      // private browsing: the choice lasts for the page only
    }
  };
  const money = (value: number | string) =>
    formatMoney(typeof value === "number" ? asText(value) : value, { locale, currency });

  const points = useMemo(
    () =>
      lines.map((line) => ({
        principal: Math.max(0, cents(line.principal)),
        interest: Math.max(0, cents(line.interest)),
      })),
    [lines],
  );
  const max = Math.max(1, ...points.map((p) => p.principal + p.interest));
  const innerW = WIDTH - PAD.left - PAD.right;
  const innerH = HEIGHT - PAD.top - PAD.bottom;
  const x = (i: number) =>
    PAD.left + (points.length <= 1 ? innerW / 2 : (i / (points.length - 1)) * innerW);
  const y = (value: number) => PAD.top + innerH - (value / max) * innerH;
  const area = (top: (i: number) => number, bottom: (i: number) => number) => {
    if (!points.length) return "";
    const upper = points.map((_, i) => `${x(i).toFixed(1)},${top(i).toFixed(1)}`);
    const lower = points.map((_, i) => `${x(i).toFixed(1)},${bottom(i).toFixed(1)}`).reverse();
    return `M${upper.join("L")}L${lower.join("L")}Z`;
  };
  const principalPath = area(
    (i) => y(points[i]!.principal),
    () => y(0),
  );
  const interestPath = area(
    (i) => y(points[i]!.principal + points[i]!.interest),
    (i) => y(points[i]!.principal),
  );
  const current = lines[Math.min(focus, lines.length - 1)];
  const onKey = (event: KeyboardEvent<HTMLDivElement>) => {
    const last = lines.length - 1;
    const moves: Record<string, number> = {
      ArrowRight: Math.min(last, focus + 1),
      ArrowLeft: Math.max(0, focus - 1),
      Home: 0,
      End: last,
    };
    if (event.key in moves) {
      event.preventDefault();
      setFocus(moves[event.key]!);
    }
  };
  const years = byYear(lines);
  const ticks = [0, max / 2, max];

  return (
    <section aria-labelledby={`${ids}-title`} className="rounded-md border border-border p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 id={`${ids}-title`} className="text-base font-semibold">
          {fm(cm.title)}
        </h3>
        <div
          role="radiogroup"
          aria-label={fm(cm.view)}
          className="inline-flex rounded-md border border-border"
        >
          {(["chart", "table"] as const).map((option) => (
            <button
              key={option}
              type="button"
              role="radio"
              aria-checked={view === option}
              onClick={() => choose(option)}
              className={
                view === option
                  ? "min-h-touch-target bg-surface-inverse px-3 text-sm font-semibold text-fg-inverse"
                  : "min-h-touch-target px-3 text-sm"
              }
            >
              {option === "chart" ? fm(cm.chart) : fm(cm.table)}
            </button>
          ))}
        </div>
      </div>
      {view === "chart" ? (
        <div className="mt-3">
          <ul className="mb-2 flex gap-4 text-sm" aria-label={fm(cm.legend)}>
            <li className="inline-flex items-center gap-2">
              <svg width="16" height="12" aria-hidden="true">
                <rect width="16" height="12" fill="var(--color-blue-700)" />
              </svg>
              {fm(cm.principal)}
            </li>
            <li className="inline-flex items-center gap-2">
              <svg width="16" height="12" aria-hidden="true">
                <rect
                  width="16"
                  height="12"
                  fill={`url(#${ids}-hatch)`}
                  stroke="var(--color-amber-700)"
                />
              </svg>
              {fm(cm.interest)}
            </li>
          </ul>
          <div
            tabIndex={0}
            role="group"
            aria-label={fm(cm.chartLabel, { count: lines.length })}
            aria-describedby={`${ids}-readout ${ids}-keys`}
            onKeyDown={onKey}
            className="outline-none focus-visible:outline-2 focus-visible:outline-border-focus"
            data-testid="principal-interest-chart"
          >
            <svg viewBox={`0 0 ${WIDTH} ${HEIGHT}`} className="h-auto w-full" aria-hidden="true">
              <defs>
                <pattern
                  id={`${ids}-hatch`}
                  width="6"
                  height="6"
                  patternUnits="userSpaceOnUse"
                  patternTransform="rotate(45)"
                >
                  <rect width="6" height="6" fill="var(--color-amber-700)" opacity="0.35" />
                  <line
                    x1="0"
                    y1="0"
                    x2="0"
                    y2="6"
                    stroke="var(--color-amber-700)"
                    strokeWidth="2"
                  />
                </pattern>
              </defs>
              {ticks.map((tick) => (
                <g key={tick}>
                  <line
                    x1={PAD.left}
                    x2={WIDTH - PAD.right}
                    y1={y(tick)}
                    y2={y(tick)}
                    stroke="var(--color-border, #D9DCE1)"
                    strokeWidth="1"
                  />
                  <text
                    x={PAD.left - 6}
                    y={y(tick) + 4}
                    textAnchor="end"
                    fontSize="11"
                    fill="currentColor"
                  >
                    {money(Math.round(tick))}
                  </text>
                </g>
              ))}
              <path d={principalPath} fill="var(--color-blue-700)" />
              <path
                d={interestPath}
                fill={`url(#${ids}-hatch)`}
                stroke="var(--color-amber-700)"
                strokeWidth="1"
              />
              {current ? (
                <line
                  x1={x(focus)}
                  x2={x(focus)}
                  y1={PAD.top}
                  y2={PAD.top + innerH}
                  stroke="currentColor"
                  strokeDasharray="3 3"
                />
              ) : null}
              {lines.length ? (
                <>
                  <text x={PAD.left} y={HEIGHT - 8} fontSize="11" fill="currentColor">
                    {formatDate(lines[0]!.date, { locale })}
                  </text>
                  <text
                    x={WIDTH - PAD.right}
                    y={HEIGHT - 8}
                    fontSize="11"
                    textAnchor="end"
                    fill="currentColor"
                  >
                    {formatDate(lines.at(-1)!.date, { locale })}
                  </text>
                </>
              ) : null}
            </svg>
          </div>
          <p
            id={`${ids}-readout`}
            aria-live="polite"
            className="mt-2 text-sm tabular-nums"
            data-testid="chart-readout"
          >
            {current
              ? fm(cm.readout, {
                  n: current.n,
                  date: formatDate(current.date, { locale }),
                  interest: money(current.interest),
                  principal: money(current.principal),
                  balance: money(current.closing),
                })
              : null}
          </p>
          <p id={`${ids}-keys`} className="text-xs text-fg-muted">
            {fm(cm.keys)}
          </p>
        </div>
      ) : (
        <div className="mt-3 flex flex-col gap-3">
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" aria-label={fm(cm.byYear)}>
              <thead>
                <tr>
                  <th scope="col" className="text-start">
                    {fm(cm.year)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(cm.payments)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(cm.interest)}
                  </th>
                  <th scope="col" className="text-end">
                    {fm(cm.principal)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {years.map((row) => (
                  <tr key={row.year}>
                    <th scope="row" className="text-start font-normal">
                      {row.year}
                    </th>
                    <td className="text-end tabular-nums">{row.payments}</td>
                    <td className="text-end tabular-nums">{money(row.interest)}</td>
                    <td className="text-end tabular-nums">{money(row.principal)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <details>
            <summary className="cursor-pointer text-sm underline">{fm(cm.byPayment)}</summary>
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table className="mt-2 w-full text-sm" aria-label={fm(cm.byPaymentTable)}>
                <thead>
                  <tr>
                    <th scope="col" className="text-end">
                      {fm(cm.number)}
                    </th>
                    <th scope="col" className="text-start">
                      {fm(cm.date)}
                    </th>
                    <th scope="col" className="text-end">
                      {fm(cm.interest)}
                    </th>
                    <th scope="col" className="text-end">
                      {fm(cm.principal)}
                    </th>
                    <th scope="col" className="text-end">
                      {fm(cm.balance)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {lines.map((line) => (
                    <tr key={line.n}>
                      <td className="text-end tabular-nums">{line.n}</td>
                      <td>{formatDate(line.date, { locale })}</td>
                      <td className="text-end tabular-nums">{money(line.interest)}</td>
                      <td className="text-end tabular-nums">{money(line.principal)}</td>
                      <td className="text-end tabular-nums">{money(line.closing)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </details>
        </div>
      )}
    </section>
  );
}
