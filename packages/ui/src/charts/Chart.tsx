"use client";

/**
 * Bar and line charts (K-05-T08, restyled in Z-03) for the dashboard and reports — no chart
 * library in the design system, so the rules below hold by construction:
 *
 * - **Zero rendering rule (gap-60)** — the value axis always includes 0 and is drawn from real
 *   tick labels: an empty or all-zero chart shows `$0` (and `$1`), never "—k" or a blank plot.
 *   Negative values go below the zero line, which stays the baseline.
 * - **CAD axis format** — compact Canadian dollars in the locale: `$0`, `$5K`, `$12.5K`, `$1.2M`
 *   (fr-CA `0 $`, `5 k $`); exact amounts (`$1,234.56`) in the readout and the table.
 * - **One category in focus** — the bar chart reads out the exact figures of the one you point at
 *   or move to (each is a button, named with its amounts); the mark behind it glides along.
 * - **Table fallback** — "Show as table" swaps the chart for a table of the exact amounts (every
 *   category, `$0.00` for empty ones): the accessible alternative and the print view.
 * - **One axis**, at most two series in a fixed order, told apart by shape and not by hue: solid
 *   ink, then the same bar in outline (lines: solid, then dashed); a legend for two series, none
 *   for one (the title names it); recessive grid.
 *
 * Every text comes from the caller (`labels`); amounts are decimal strings or numbers.
 */
import { useId, useMemo, useState, type ReactNode } from "react";

import { RollingText } from "../craft/RollingText";
import { formatMoney, type Amount } from "../format/format";
import { intlLocale, type AppLocale } from "../format/locale";
import { cn } from "../primitives/cn";

/** Line strokes, in order: the page's tone, then ink (the second line is dashed as well). */
export const CHART_SERIES = ["var(--n9-tone-deep)", "var(--n9-text)"] as const;

export interface ChartCategory {
  key: string;
  /** Axis label, e.g. "Jun". */
  label: string;
  /** Full name for the readout and the table, e.g. "June 2026" (default: the label). */
  title?: string;
}

export interface ChartSeries {
  key: string;
  label: string;
  /** One value per category, in the categories' order (missing → 0). */
  values: Amount[];
}

export interface ChartLabels {
  /** Accessible name of the chart: "Cash in and out, last 6 months". */
  chart: string;
  showTable: string;
  showChart: string;
  /** Heading of the table's category column, e.g. "Month". */
  category: string;
  /** Tooltip of one point: (series, category, amount) → "Money in, Jun: $1,250.00". */
  point?: (series: string, category: string, amount: string) => string;
}

export interface ChartProps {
  categories: ChartCategory[];
  series: ChartSeries[];
  locale: AppLocale;
  labels: ChartLabels;
  /** Drawing height in px (default 200); the width follows the container. */
  height?: number;
  className?: string;
}

// ---- scale -------------------------------------------------------------------------------------

function toNumber(value: Amount | undefined): number {
  const n = Number(value ?? 0);
  return Number.isFinite(n) ? n : 0;
}

/**
 * Value-axis ticks: "nice" steps (1, 2, 2.5, 5 × 10ⁿ) from ≤ min to ≥ max, **always including 0**.
 * All zero (or no data) → `[0, 1]`: the axis still has real labels.
 */
export function chartTicks(values: number[], count = 4): number[] {
  const finite = values.filter(Number.isFinite);
  const min = Math.min(0, ...finite);
  const max = Math.max(0, ...finite);
  if (min === 0 && max === 0) return [0, 1];
  const raw = (max - min) / count;
  const power = 10 ** Math.floor(Math.log10(raw));
  const step = ([1, 2, 2.5, 5, 10].find((m) => m * power >= raw) ?? 10) * power;
  const first = Math.floor(min / step) * step;
  const last = Math.ceil(max / step) * step;
  const ticks: number[] = [];
  for (let v = first; v <= last + step / 2; v += step) ticks.push(Math.round(v * 100) / 100);
  return ticks.map((t) => (Object.is(t, -0) ? 0 : t));
}

const axisFormats = new Map<string, Intl.NumberFormat>();

/** A tick label in compact Canadian dollars: `$0`, `$5K`, `$12.5K`, `$1.2M` (fr-CA `5 k $`). */
export function formatAxisMoney(value: number, locale: AppLocale): string {
  const key = intlLocale(locale);
  let format = axisFormats.get(key);
  if (!format) {
    format = new Intl.NumberFormat(key, {
      style: "currency",
      currency: "CAD",
      notation: "compact",
      minimumFractionDigits: 0,
      maximumFractionDigits: 1,
    });
    axisFormats.set(key, format);
  }
  return format.format(Object.is(value, -0) ? 0 : value);
}

// ---- shared frame ------------------------------------------------------------------------------

const WIDTH = 640; // viewBox width; the SVG scales to its container
const LEFT = 56;
const RIGHT = 8;
const TOP = 8;
const BOTTOM = 24;

interface Frame {
  ticks: number[];
  y: (value: number) => number;
  plotWidth: number;
  height: number;
  shown: ChartSeries[];
}

/** At most two series: a third is left out with a warning, never given an invented look. */
function useShown(series: ChartSeries[]): ChartSeries[] {
  return useMemo(() => {
    if (series.length > CHART_SERIES.length) {
      console.warn(
        `Charts show at most ${CHART_SERIES.length} series; fold the rest into "Other" or use small multiples.`,
      );
    }
    return series.slice(0, CHART_SERIES.length);
  }, [series]);
}

function useFrame(series: ChartSeries[], categories: ChartCategory[], height: number): Frame {
  const shown = useShown(series);
  return useMemo(() => {
    const values = shown.flatMap((s) => categories.map((_, i) => toNumber(s.values[i])));
    const ticks = chartTicks(values);
    const low = ticks[0] ?? 0;
    const high = ticks.at(-1) ?? 1;
    const plotHeight = height - TOP - BOTTOM;
    const y = (value: number) => TOP + ((high - value) / (high - low || 1)) * plotHeight;
    return { ticks, y, plotWidth: WIDTH - LEFT - RIGHT, height, shown };
  }, [shown, categories, height]);
}

function Axis({
  frame,
  categories,
  locale,
  x,
}: {
  frame: Frame;
  categories: ChartCategory[];
  locale: AppLocale;
  x: (index: number) => number;
}) {
  return (
    <g aria-hidden="true" className="text-[11px]" fill="currentColor">
      {frame.ticks.map((tick) => (
        <g key={tick} data-tick={tick}>
          <line
            x1={LEFT}
            x2={WIDTH - RIGHT}
            y1={frame.y(tick)}
            y2={frame.y(tick)}
            stroke={tick === 0 ? "var(--n9-border-strong)" : "var(--n9-border)"}
            strokeWidth={1}
          />
          <text
            x={LEFT - 6}
            y={frame.y(tick)}
            textAnchor="end"
            dominantBaseline="middle"
            className="fill-fg-muted"
          >
            {formatAxisMoney(tick, locale)}
          </text>
        </g>
      ))}
      {categories.map((category, i) => (
        <text
          key={category.key}
          x={x(i)}
          y={frame.height - 6}
          textAnchor="middle"
          className="fill-fg-muted"
        >
          {category.label}
        </text>
      ))}
    </g>
  );
}

function Legend({ series }: { series: ChartSeries[] }) {
  if (series.length < 2) return null;
  return (
    <ul className="flex flex-wrap gap-4 text-xs text-fg-muted" data-chart-legend="">
      {series.map((s, i) => (
        <li key={s.key} className="flex items-center gap-1.5">
          <span
            aria-hidden="true"
            className={cn("inline-block w-4 border-t-2", i === 1 && "border-dashed")}
            style={{ borderColor: CHART_SERIES[i] }}
          />
          {s.label}
        </li>
      ))}
    </ul>
  );
}

function ChartTable({
  categories,
  series,
  locale,
  labels,
  id,
}: {
  categories: ChartCategory[];
  series: ChartSeries[];
  locale: AppLocale;
  labels: ChartLabels;
  id: string;
}) {
  return (
    <table id={id} className="n9-focus-in w-full text-sm" data-chart-table="">
      <caption className="sr-only">{labels.chart}</caption>
      <thead>
        <tr className="border-b border-border text-xs text-fg-muted">
          <th scope="col" className="py-1.5 text-start font-medium">
            {labels.category}
          </th>
          {series.map((s) => (
            <th key={s.key} scope="col" className="py-1.5 text-end font-medium">
              {s.label}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {categories.map((category, i) => (
          <tr key={category.key} className="border-b border-border">
            <th scope="row" className="py-1.5 text-start font-normal">
              {category.title ?? category.label}
            </th>
            {series.map((s) => (
              <td key={s.key} className="py-1.5 text-end tabular-nums">
                {formatMoney(String(s.values[i] ?? "0"), { locale })}
              </td>
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  );
}

const TOGGLE = "text-sm font-medium text-fg underline underline-offset-4 hover:no-underline";

function ChartShell({
  props,
  frame,
  children,
}: {
  props: ChartProps;
  frame: Frame;
  children: ReactNode;
}) {
  const { categories, locale, labels, className } = props;
  const [table, setTable] = useState(false);
  const id = useId();
  return (
    <div className={cn("flex flex-col items-start gap-2", className)} data-chart="">
      {table ? (
        <ChartTable
          id={id}
          categories={categories}
          series={frame.shown}
          locale={locale}
          labels={labels}
        />
      ) : (
        <>
          <svg
            role="img"
            aria-label={labels.chart}
            viewBox={`0 0 ${WIDTH} ${frame.height}`}
            className="h-auto w-full text-fg-muted"
            preserveAspectRatio="xMidYMid meet"
          >
            {children}
          </svg>
          <Legend series={frame.shown} />
        </>
      )}
      <button
        type="button"
        className={TOGGLE}
        aria-controls={table ? id : undefined}
        aria-expanded={table}
        onClick={() => setTable((t) => !t)}
      >
        {table ? labels.showChart : labels.showTable}
      </button>
    </div>
  );
}

function pointTitle(
  labels: ChartLabels,
  series: ChartSeries,
  category: ChartCategory,
  value: Amount | undefined,
  locale: AppLocale,
): string {
  const amount = formatMoney(String(value ?? "0"), { locale });
  return labels.point
    ? labels.point(series.label, category.label, amount)
    : `${series.label}, ${category.label}: ${amount}`;
}

// ---- bar chart ---------------------------------------------------------------------------------

/** The full name of a category, with the words on screen in it ("Feb, February 2026"; WCAG 2.5.3). */
function spoken({ title, label }: ChartCategory): string {
  if (!title || title === label) return label;
  return ` ${title} `.includes(` ${label} `) ? title : `${label}, ${title}`;
}

/** The category a chart opens on: the last one with a figure, or simply the last. */
function latest(series: ChartSeries[], count: number): number {
  for (let i = count - 1; i >= 0; i -= 1)
    if (series.some((s) => toNumber(s.values[i]) !== 0)) return i;
  return Math.max(0, count - 1);
}

export function BarChart(props: ChartProps) {
  const { categories, series, locale, labels, height = 214, className } = props;
  const shown = useShown(series);
  const [chosen, setChosen] = useState<number | null>(null);
  const [table, setTable] = useState(false);
  const id = useId();

  const ticks = chartTicks(
    shown.flatMap((s) => categories.map((_, i) => toNumber(s.values[i]))),
    3,
  );
  const low = ticks[0] ?? 0;
  const span = (ticks.at(-1) ?? 1) - low || 1;
  const percent = (value: number) => ((value - low) / span) * 100;
  const at = Math.min(chosen ?? latest(shown, categories.length), categories.length - 1);
  const focus = categories[at];
  const exact = (value: Amount | undefined) => formatMoney(String(value ?? "0"), { locale });
  const slot = 100 / Math.max(categories.length, 1);

  return (
    <div className={cn("flex flex-col gap-2", className)} data-chart="">
      <div className="flex flex-wrap items-center gap-x-6 gap-y-1">
        {focus ? (
          <p className="min-w-[5.75rem] font-semibold text-fg" data-chart-focus="">
            {focus.title ?? focus.label}
          </p>
        ) : null}
        <ul
          className="flex flex-wrap gap-x-6 gap-y-1 text-sm text-fg"
          data-chart-legend={shown.length > 1 ? "" : undefined}
          data-chart-readout=""
        >
          {shown.map((s, i) => (
            <li key={s.key} className="flex items-center gap-2">
              {shown.length > 1 ? (
                <span
                  aria-hidden="true"
                  className="n9-plot-swatch"
                  data-look={i === 0 ? "solid" : "outline"}
                />
              ) : null}
              <span>{s.label}</span>
              <RollingText value={exact(s.values[at])} className="font-semibold" />
            </li>
          ))}
        </ul>
        <button
          type="button"
          className={cn(TOGGLE, "ms-auto")}
          aria-controls={table ? id : undefined}
          aria-expanded={table}
          onClick={() => setTable((on) => !on)}
        >
          {table ? labels.showChart : labels.showTable}
        </button>
      </div>
      {table ? (
        <ChartTable
          id={id}
          categories={categories}
          series={shown}
          locale={locale}
          labels={labels}
        />
      ) : (
        <div role="group" aria-label={labels.chart} className="n9-plot" style={{ height }}>
          <span
            aria-hidden="true"
            className="n9-plot-mark"
            style={{ width: `${slot}%`, insetInlineStart: `${slot * at}%` }}
          />
          <div aria-hidden="true" className="n9-plot-bars block!">
            {ticks.map((tick) => (
              <span
                key={tick}
                data-tick={tick}
                className="n9-plot-tick"
                style={{ bottom: `${percent(tick)}%` }}
              >
                {formatAxisMoney(tick, locale)}
              </span>
            ))}
          </div>
          {categories.map((category, i) => (
            <button
              key={category.key}
              type="button"
              className="n9-plot-slot"
              data-category={category.key}
              data-on={i === at ? "true" : "false"}
              aria-pressed={i === at}
              aria-label={`${spoken(category)}: ${shown
                .map((s) => `${s.label} ${exact(s.values[i])}`)
                .join(", ")}`}
              onPointerEnter={() => setChosen(i)}
              onFocus={() => setChosen(i)}
              onClick={() => setChosen(i)}
            >
              <span aria-hidden="true" className="n9-plot-bars">
                {shown.map((s, si) => {
                  const value = toNumber(s.values[i]);
                  return (
                    <span key={s.key} className="n9-plot-column">
                      {value !== 0 ? (
                        <span
                          data-bar={`${s.key}:${category.key}`}
                          data-series={s.key}
                          data-look={si === 0 ? "solid" : "outline"}
                          data-below={value < 0 ? "true" : undefined}
                          className="n9-plot-bar"
                          style={{
                            // Never thinner than a hairline: a small amount is still an amount.
                            height: `max(3px, ${Math.abs(percent(value) - percent(0))}%)`,
                            bottom: `${percent(Math.min(value, 0))}%`,
                          }}
                        />
                      ) : null}
                    </span>
                  );
                })}
              </span>
              <span aria-hidden="true" className="n9-plot-label">
                {category.label}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

// ---- line chart --------------------------------------------------------------------------------

export function LineChart(props: ChartProps) {
  const { categories, series, locale, labels, height = 200 } = props;
  const frame = useFrame(series, categories, height);
  const step = categories.length > 1 ? frame.plotWidth / (categories.length - 1) : 0;
  const x = (i: number) => (categories.length > 1 ? LEFT + step * i : LEFT + frame.plotWidth / 2);
  return (
    <ChartShell props={props} frame={frame}>
      <Axis frame={frame} categories={categories} locale={locale} x={x} />
      {frame.shown.map((s, si) => {
        const points = categories.map((_, i) => `${x(i)},${frame.y(toNumber(s.values[i]))}`);
        return (
          <g key={s.key} data-series={s.key}>
            {points.length > 1 ? (
              <polyline
                points={points.join(" ")}
                fill="none"
                stroke={CHART_SERIES[si]}
                strokeWidth={2}
                strokeLinejoin="round"
                strokeLinecap="round"
                strokeDasharray={si === 1 ? "2 6" : undefined}
              />
            ) : null}
            {categories.map((category, i) => (
              <circle
                key={category.key}
                data-point={`${s.key}:${category.key}`}
                cx={x(i)}
                cy={frame.y(toNumber(s.values[i]))}
                r={4}
                fill={CHART_SERIES[si]}
                stroke="var(--n9-surface)"
                strokeWidth={2}
              >
                <title>{pointTitle(labels, s, category, s.values[i], locale)}</title>
              </circle>
            ))}
          </g>
        );
      })}
    </ChartShell>
  );
}
