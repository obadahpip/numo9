"use client";

/**
 * The item's Analytics tab (H-09-T10, wireframe H-09.3 markers 4–5),
 * `/o/:org/inventory/items/:id/analytics`: the item's rank by revenue, quantity and margin over
 * the last 90 days (with the rank movement against the 90 days before and its ABC class; "Not
 * sold" when it has no sales; margin rank only for items with cost), and a sparkline of its
 * revenue per month over the last 12 months (Recharts, 2 px line in series slot 1, the last point
 * marked, the last month's amount beside it) with "Show as table" as its accessible alternative.
 * Links to the best-sellers screen.
 */
import { CHART_SERIES, formatDate, formatMoney, formatNumber, type AppLocale } from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useEffect, useState } from "react";
import { Line, LineChart, ResponsiveContainer } from "recharts";

import { useFormatMessage } from "@/i18n";
import { itemsApi, type Item } from "@/items/api";
import { iem } from "@/items/editorMessages";

import { analyticsApi, type ItemAnalytics, type RankInfo } from "./analyticsApi";
import { am } from "./analyticsMessages";
import { AbcChip, Movement } from "./BestSellers";
import { aim } from "./itemAnalyticsMessages";
import { ItemTabs } from "./StockCard";

type Fm = ReturnType<typeof useFormatMessage>;

function RankTile({ label, info, fm }: Readonly<{ label: string; info: RankInfo | null; fm: Fm }>) {
  return (
    <div className="rounded-lg border border-border bg-surface-muted p-3" data-rank-tile="">
      <p className="text-xs font-medium text-fg-muted">{label}</p>
      {info?.rank ? (
        <p className="flex items-baseline gap-2 text-lg font-bold">
          <span>{fm(aim.rankOf, { rank: info.rank, of: info.of })}</span>
          <Movement movement={info.movement} fm={fm} />
        </p>
      ) : (
        <p className="text-lg font-bold text-fg-muted">
          {info ? fm(aim.notRanked) : fm(am.notApplicable)}
        </p>
      )}
    </div>
  );
}

/** The sparkline's points: revenue per month as numbers. */
export function sparkPoints(trend: ItemAnalytics["trend"]): { month: string; revenue: number }[] {
  return trend.map((m) => ({ month: m.month, revenue: Number(m.revenue) || 0 }));
}

export function ItemAnalyticsBody({
  org,
  data,
  locale,
  fm,
}: Readonly<{ org: string; data: ItemAnalytics; locale: AppLocale; fm: Fm }>) {
  const [table, setTable] = useState(false);
  const points = sparkPoints(data.trend);
  const sold = data.trend.some((m) => Number(m.revenue) !== 0 || Number(m.qty) !== 0);
  const last = data.trend.at(-1);
  const month = (value: string) =>
    new Intl.DateTimeFormat(locale, { month: "short", year: "numeric" }).format(
      new Date(`${value}-15T12:00:00Z`),
    );
  const span = {
    from: formatDate(data.period.from, { locale }),
    to: formatDate(data.period.to, { locale }),
  };
  return (
    <div className="flex flex-col gap-4" data-item-analytics="">
      <div className="grid gap-3 md:grid-cols-3">
        <RankTile label={fm(aim.rankRevenue)} info={data.ranks.revenue} fm={fm} />
        <RankTile label={fm(aim.rankQty)} info={data.ranks.qty} fm={fm} />
        <RankTile
          label={fm(aim.rankMargin)}
          info={data.has_cost ? data.ranks.margin : null}
          fm={fm}
        />
      </div>
      <p className="flex items-center gap-2 text-xs text-fg-muted">
        {data.abc ? fm(aim.last90, { ...span, abc: data.abc }) : fm(aim.last90NoClass, span)}
        <AbcChip letter={data.abc} fm={fm} />
      </p>
      <section className="rounded-lg border border-border p-4" aria-labelledby="item-trend">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <h2 id="item-trend" className="text-base font-semibold">
            {fm(aim.trendTitle)}
          </h2>
          {last && sold ? (
            <p className="text-sm font-semibold tabular-nums" data-testid="trend-last">
              {fm(aim.trendLast, {
                month: month(last.month),
                amount: formatMoney(last.revenue, { locale }),
              })}
            </p>
          ) : null}
        </div>
        {!sold ? (
          <p className="mt-2 text-sm text-fg-muted">{fm(aim.noSales)}</p>
        ) : table ? (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="mt-2 w-full text-sm" data-testid="trend-table">
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="py-1 text-start font-medium">
                    {fm(aim.month)}
                  </th>
                  <th scope="col" className="py-1 text-end font-medium">
                    {fm(am.qty)}
                  </th>
                  <th scope="col" className="py-1 text-end font-medium">
                    {fm(am.revenue)}
                  </th>
                  <th scope="col" className="py-1 text-end font-medium">
                    {fm(am.margin)}
                  </th>
                </tr>
              </thead>
              <tbody>
                {data.trend.map((m) => (
                  <tr key={m.month} className="border-t border-border">
                    <td className="py-1">{month(m.month)}</td>
                    <td className="py-1 text-end tabular-nums">
                      {formatNumber(m.qty, { locale })}
                    </td>
                    <td className="py-1 text-end tabular-nums">
                      {formatMoney(m.revenue, { locale })}
                    </td>
                    <td className="py-1 text-end tabular-nums">
                      {m.margin === null ? fm(am.notApplicable) : formatMoney(m.margin, { locale })}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        ) : (
          <div
            role="img"
            aria-label={fm(aim.trendTitle)}
            className="mt-2 h-24 w-full"
            data-sparkline=""
          >
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={points} margin={{ top: 6, right: 8, bottom: 6, left: 8 }}>
                <Line
                  type="monotone"
                  dataKey="revenue"
                  stroke={CHART_SERIES[0]}
                  strokeWidth={2}
                  isAnimationActive={false}
                  dot={(props: { cx?: number; cy?: number; index?: number }) =>
                    props.index === points.length - 1 ? (
                      <circle key="last" cx={props.cx} cy={props.cy} r={4} fill={CHART_SERIES[0]} />
                    ) : (
                      <g key={`p-${props.index}`} />
                    )
                  }
                />
              </LineChart>
            </ResponsiveContainer>
          </div>
        )}
        {sold ? (
          <button
            type="button"
            className="mt-2 text-sm text-fg-accent underline"
            onClick={() => setTable((on) => !on)}
          >
            {table ? fm(aim.showChart) : fm(aim.showTable)}
          </button>
        ) : null}
      </section>
      <Link
        href={`/o/${org}/inventory/analytics/best-sellers`}
        className="text-sm text-fg-accent underline"
      >
        {fm(aim.openBestSellers)}
      </Link>
    </div>
  );
}

export function ItemAnalyticsScreen({ org, id }: Readonly<{ org: string; id: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [item, setItem] = useState<Item | null>(null);
  const [data, setData] = useState<ItemAnalytics | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    void itemsApi.get(org, id).then((r) => {
      if (r.status === 200) setItem(r.body);
    });
    void analyticsApi.item(org, id).then((r) => {
      if (r.status === 200) setData(r.body);
      else setFailed(true);
    });
  }, [org, id]);
  return (
    <div className="flex max-w-6xl flex-col gap-4" data-item-analytics-screen="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {item ? fm(iem.title, { code: item.code, name: item.name }) : null}
      </h1>
      <ItemTabs
        org={org}
        item={id}
        current="analytics"
        stock={item?.type === "tracked"}
        tracking={(item?.tracking_mode ?? "none") !== "none"}
        analytics
      />
      {failed ? <p role="alert">{fm(aim.loadError)}</p> : null}
      {data ? <ItemAnalyticsBody org={org} data={data} locale={locale} fm={fm} /> : null}
    </div>
  );
}
