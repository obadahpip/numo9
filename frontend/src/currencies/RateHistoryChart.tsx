"use client";

/**
 * Exchange-rate history chart (R-01-T09), drawn with Recharts: the published (feed) rate as a thin
 * dashed line and the rate documents use — the override where there is one — as the solid line,
 * with a marker on override days. The same figures are in the table under it (exact values,
 * screen readers), so the chart itself is a labelled image.
 */
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import type { HistoryDay } from "./api";

export interface RateHistoryChartProps {
  /** Accessible name, e.g. "USD to CAD, last 90 days". */
  label: string;
  days: HistoryDay[];
  publishedLabel: string;
  usedLabel: string;
  formatDate: (iso: string) => string;
  formatRate: (value: number) => string;
}

interface Point {
  date: string;
  published: number | null;
  used: number | null;
  override: boolean;
}

export function toPoints(days: HistoryDay[]): Point[] {
  const number = (value: string | null) => (value === null ? null : Number(value));
  return days.map((day) => ({
    date: day.date,
    published: number(day.feed_rate),
    used: number(day.rate),
    override: day.override !== null,
  }));
}

export function RateHistoryChart({
  label,
  days,
  publishedLabel,
  usedLabel,
  formatDate,
  formatRate,
}: Readonly<RateHistoryChartProps>) {
  const points = toPoints(days);
  return (
    <div role="img" aria-label={label} className="h-64 w-full" data-rate-chart="">
      <ResponsiveContainer width="100%" height="100%">
        <LineChart data={points} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-border)" />
          <XAxis dataKey="date" tickFormatter={formatDate} minTickGap={24} />
          <YAxis
            domain={["auto", "auto"]}
            tickFormatter={(value: number) => formatRate(value)}
            width={72}
          />
          <Tooltip
            labelFormatter={(value) => formatDate(String(value))}
            formatter={(value) => formatRate(Number(value))}
          />
          <Line
            name={publishedLabel}
            type="monotone"
            dataKey="published"
            stroke="var(--color-fg-muted)"
            strokeDasharray="4 4"
            strokeWidth={1.5}
            dot={false}
            connectNulls
            isAnimationActive={false}
          />
          <Line
            name={usedLabel}
            type="monotone"
            dataKey="used"
            stroke="var(--color-blue-700)"
            strokeWidth={2}
            dot={(props: { cx?: number; cy?: number; payload?: Point; index?: number }) =>
              props.payload?.override ? (
                <circle
                  key={`override-${props.index}`}
                  cx={props.cx}
                  cy={props.cy}
                  r={4}
                  fill="var(--color-amber-700)"
                />
              ) : (
                <g key={`dot-${props.index}`} />
              )
            }
            connectNulls
            isAnimationActive={false}
          />
        </LineChart>
      </ResponsiveContainer>
    </div>
  );
}
