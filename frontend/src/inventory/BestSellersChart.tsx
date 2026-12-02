"use client";

/**
 * The best-sellers bar chart (H-09-T09, chart spec in wireframes H-09): horizontal bars, drawn
 * with Recharts like the exchange-rate history chart. One series, so no legend (the title names
 * the metric); series slot 1 of the design system (`--color-blue-700`, `CHART_SERIES[0]`); bars
 * anchored at 0 with a 4 px rounded data end and gaps between them; the value axis always
 * includes 0 (negative margins go left of it); value labels and tooltips in text tokens. The
 * table view is the accessible alternative, so the chart itself is a labelled image; a bar opens
 * the lines behind it (`onSelect`).
 */
import { CHART_SERIES } from "@numo9/ui";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { metricNumber, type RankingRow } from "./analyticsApi";

export interface BestSellersChartProps {
  rows: RankingRow[];
  /** Accessible name: "Revenue by item, 1 Oct 2026 – 30 Nov 2026". */
  label: string;
  formatValue: (value: number) => string;
  formatAxis: (value: number) => string;
  tooltip: (row: RankingRow) => string;
  onSelect?: (row: RankingRow) => void;
}

const ROW_HEIGHT = 36;

interface Point {
  key: string;
  name: string;
  value: number;
  row: RankingRow;
}

export function chartPoints(rows: RankingRow[]): Point[] {
  return rows.map((row) => ({
    key: `${row.rank}-${row.item.code}`,
    name: `${row.rank}. ${row.item.code} ${row.item.name}`,
    value: metricNumber(row),
    row,
  }));
}

export function BestSellersChart({
  rows,
  label,
  formatValue,
  formatAxis,
  tooltip,
  onSelect,
}: Readonly<BestSellersChartProps>) {
  const points = chartPoints(rows);
  const low = Math.min(0, ...points.map((p) => p.value));
  const high = Math.max(0, ...points.map((p) => p.value));
  return (
    <div
      role="img"
      aria-label={label}
      className="w-full"
      style={{ height: Math.max(120, points.length * ROW_HEIGHT + 40) }}
      data-best-sellers-chart=""
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart
          data={points}
          layout="vertical"
          margin={{ top: 4, right: 88, bottom: 4, left: 8 }}
          barCategoryGap={4}
        >
          <CartesianGrid horizontal={false} stroke="var(--color-border)" strokeDasharray="3 3" />
          <XAxis
            type="number"
            domain={[low, high || 1]}
            tickFormatter={formatAxis}
            stroke="var(--color-fg-muted)"
            fontSize={12}
          />
          <YAxis
            type="category"
            dataKey="name"
            width={220}
            tickLine={false}
            stroke="var(--color-fg-muted)"
            fontSize={12}
          />
          <Tooltip
            cursor={{ fill: "var(--color-bg-muted)" }}
            formatter={(_value, _name, item) => [tooltip((item.payload as Point).row), ""]}
            separator=""
          />
          <Bar
            dataKey="value"
            fill={CHART_SERIES[0]}
            radius={[0, 4, 4, 0]}
            isAnimationActive={false}
            cursor={onSelect ? "pointer" : undefined}
            onClick={(entry) => onSelect?.((entry as unknown as Point).row)}
          >
            <LabelList
              dataKey="value"
              position="right"
              fontSize={12}
              fill="var(--color-fg)"
              formatter={(value: unknown) => formatValue(Number(value))}
            />
          </Bar>
        </BarChart>
      </ResponsiveContainer>
    </div>
  );
}
