"use client";

/**
 * Best sellers (H-09-T09, wireframes H-09.1 / H-09.2), `/o/:org/inventory/analytics/best-sellers`:
 * items ranked by quantity, revenue, margin $ or margin % (segmented control) over a period preset
 * or a custom range, compared with the period just before (rank movement ▲ / ▼ / = / new — a
 * glyph and a number, never colour alone), filtered by category, location, customer, price list
 * and item type; top or bottom N. A horizontal bar chart (`BestSellersChart`) or the data table
 * (its accessible alternative) with ABC chips; the ABC summary; "As of" freshness stamp with
 * Refresh; Export CSV / XLSX of the lines behind the rows shown; a row or a bar opens the drawer
 * of the invoice and credit-note lines behind it (their total = the figure). Empty state "No
 * sales in this period". Items without cost show margin "n/a".
 */
import {
  Badge,
  Button,
  Drawer,
  EmptyState,
  ErrorState,
  formatAxisMoney,
  formatDate,
  formatDateTime,
  formatMoney,
  formatNumber,
  Input,
  Select,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useState } from "react";

import { contactsApi, type ContactSummary } from "@/contacts/api";
import { useFormatMessage, type MessageDescriptor } from "@/i18n";
import { itemsApi, priceListsApi, type Category, type PriceList } from "@/items/api";

import { stockApi, type LocationRow } from "./api";
import {
  analyticsApi,
  PRESETS,
  METRICS,
  type FactLines,
  type ItemType,
  type Metric,
  type Preset,
  type RankingParams,
  type RankingRow,
  type Rankings,
} from "./analyticsApi";
import { am } from "./analyticsMessages";
import { BestSellersChart } from "./BestSellersChart";

const ALL = "all";
const METRIC_LABELS: Record<Metric, MessageDescriptor> = {
  qty: am.metricQty,
  revenue: am.metricRevenue,
  margin: am.metricMargin,
  margin_pct: am.metricMarginPct,
};
const PRESET_LABELS: Record<Preset, MessageDescriptor> = {
  this_month: am.presetThisMonth,
  last_month: am.presetLastMonth,
  this_quarter: am.presetThisQuarter,
  last_quarter: am.presetLastQuarter,
  ytd: am.presetYtd,
  last_90_days: am.presetLast90,
  last_12_months: am.presetLast12,
};
const TYPE_LABELS: Record<ItemType, MessageDescriptor> = {
  tracked: am.typeTracked,
  untracked: am.typeUntracked,
  service: am.typeService,
};
const SHOWN = ["top:10", "top:25", "top:50", "bottom:10", "bottom:25"] as const;
const ABC_TONES = { A: "info", B: "warning", C: "neutral" } as const;

type Fm = ReturnType<typeof useFormatMessage>;

export interface Filters {
  metric: Metric;
  preset: Preset | "custom";
  from: string;
  to: string;
  category: string;
  location: string;
  customer: string;
  price_list: string;
  item_type: ItemType | "";
  shown: (typeof SHOWN)[number];
}

export const DEFAULT_FILTERS: Filters = {
  metric: "revenue",
  preset: "this_quarter",
  from: "",
  to: "",
  category: "",
  location: "",
  customer: "",
  price_list: "",
  item_type: "",
  shown: "top:10",
};

/** The API parameters of the screen's filters. */
export function paramsOf(filters: Filters): RankingParams {
  const [direction, limit] = filters.shown.split(":") as ["top" | "bottom", string];
  const custom = filters.preset === "custom" && filters.from && filters.to;
  return {
    metric: filters.metric,
    ...(custom ? { from: filters.from, to: filters.to } : {}),
    ...(filters.preset !== "custom" ? { preset: filters.preset } : {}),
    category: filters.category || undefined,
    location: filters.location || undefined,
    customer: filters.customer || undefined,
    price_list: filters.price_list || undefined,
    item_type: filters.item_type || undefined,
    direction,
    limit: Number(limit),
  };
}

/** The value of a row's metric, formatted (money, quantity or %), "n/a" for no cost. */
export function metricText(row: RankingRow, metric: Metric, locale: AppLocale, fm: Fm): string {
  if (row.value === null) return fm(am.notApplicable);
  if (metric === "qty") return formatNumber(row.value, { locale });
  if (metric === "margin_pct")
    return fm(am.percent, { value: formatNumber(row.value, { locale }) });
  return formatMoney(row.value, { locale });
}

export function Movement({ movement, fm }: Readonly<{ movement: number | null; fm: Fm }>) {
  if (movement === null) {
    return (
      <span className="text-xs font-semibold text-fg-muted" data-movement="new">
        {fm(am.new)}
      </span>
    );
  }
  if (movement === 0) {
    return (
      <span className="text-fg-muted" data-movement="same">
        <span aria-hidden="true">{fm(am.glyphSame)}</span>
        <span className="sr-only">{fm(am.same)}</span>
      </span>
    );
  }
  const up = movement > 0;
  const count = Math.abs(movement);
  return (
    <span
      className={up ? "font-semibold text-fg-success" : "font-semibold text-fg-danger"}
      data-movement={up ? "up" : "down"}
    >
      <span aria-hidden="true">{fm(up ? am.glyphUp : am.glyphDown, { count })}</span>
      <span className="sr-only">{fm(up ? am.up : am.down, { count })}</span>
    </span>
  );
}

export function AbcChip({ letter, fm }: Readonly<{ letter: string; fm: Fm }>) {
  if (letter !== "A" && letter !== "B" && letter !== "C") return null;
  return (
    <Badge
      tone={ABC_TONES[letter]}
      aria-label={fm(am.abcClass, { letter })}
      title={fm(am.abcClass, { letter })}
    >
      {letter}
    </Badge>
  );
}

function Segmented<T extends string>({
  label,
  value,
  options,
  onChange,
}: Readonly<{
  label: string;
  value: T;
  options: { value: T; label: string }[];
  onChange: (value: T) => void;
}>) {
  return (
    <div role="group" aria-label={label} className="inline-flex rounded-md border border-border">
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
          className={
            option.value === value
              ? "bg-fg px-3 py-1.5 text-sm font-semibold text-fg-inverse first:rounded-s-md last:rounded-e-md"
              : "px-3 py-1.5 text-sm hover:bg-surface-muted first:rounded-s-md last:rounded-e-md"
          }
        >
          {option.label}
        </button>
      ))}
    </div>
  );
}

function LinesDrawer({
  org,
  row,
  params,
  onClose,
}: Readonly<{ org: string; row: RankingRow | null; params: RankingParams; onClose: () => void }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [body, setBody] = useState<FactLines | null>(null);
  useEffect(() => {
    setBody(null);
    if (!row?.item.id) return;
    void analyticsApi.lines(org, params, row.item.id).then((r) => {
      if (r.status === 200) setBody(r.body);
    });
  }, [org, row, params]);
  const money = (value: string | null) =>
    value === null ? fm(am.notApplicable) : formatMoney(value, { locale });
  return (
    <Drawer
      open={row !== null}
      onOpenChange={(open) => (open ? null : onClose())}
      size="lg"
      title={row ? fm(am.drawerTitle, { item: `${row.item.code} ${row.item.name}` }) : ""}
      description={
        body
          ? fm(am.drawerSummary, {
              from: formatDate(body.period.from, { locale }),
              to: formatDate(body.period.to, { locale }),
              count: body.count,
              qty: formatNumber(body.totals.qty, { locale }),
              revenue: formatMoney(body.totals.revenue, { locale }),
            })
          : undefined
      }
      closeLabel={fm(am.close)}
    >
      {body ? (
        <>
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm" data-testid="lines-table">
              <thead>
                <tr className="text-start text-fg-muted">
                  <th className="py-1 text-start font-medium">{fm(am.date)}</th>
                  <th className="py-1 text-start font-medium">{fm(am.document)}</th>
                  <th className="py-1 text-start font-medium">{fm(am.customer)}</th>
                  <th className="py-1 text-end font-medium">{fm(am.qty)}</th>
                  <th className="py-1 text-end font-medium">{fm(am.revenue)}</th>
                  <th className="py-1 text-end font-medium">{fm(am.cogs)}</th>
                </tr>
              </thead>
              <tbody>
                {body.lines.map((line, index) => (
                  <tr key={`${line.document_id}-${index}`} className="border-t border-border">
                    <td className="py-1">{formatDate(line.date, { locale })}</td>
                    <td className="py-1">
                      <span className="flex flex-wrap gap-1">
                        <Link href={line.href} className="text-fg-accent underline">
                          {line.document_number || line.kind_label}
                        </Link>
                        <span className="text-fg-muted">{line.kind_label}</span>
                      </span>
                    </td>
                    <td className="py-1">{line.customer.name}</td>
                    <td className="py-1 text-end tabular-nums">
                      {formatNumber(line.qty, { locale })}
                    </td>
                    <td className="py-1 text-end tabular-nums">{money(line.revenue)}</td>
                    <td className="py-1 text-end tabular-nums">{money(line.cogs)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="mt-3 text-xs text-fg-muted">{fm(am.drawerNote)}</p>
        </>
      ) : null}
    </Drawer>
  );
}

export function BestSellers({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [view, setView] = useState<"chart" | "table">("chart");
  const [body, setBody] = useState<Rankings | null>(null);
  const [failed, setFailed] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [queued, setQueued] = useState(false);
  const [drill, setDrill] = useState<RankingRow | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [customers, setCustomers] = useState<ContactSummary[]>([]);
  const [priceLists, setPriceLists] = useState<PriceList[]>([]);

  const params = useMemo(() => paramsOf(filters), [filters]);
  const load = useCallback(async () => {
    setFailed(false);
    const result = await analyticsApi.rankings(org, params);
    if (result.status !== 200) {
      setFailed(true);
      return;
    }
    setBody(result.body);
  }, [org, params]);

  useEffect(() => {
    void load();
  }, [load]);
  useEffect(() => {
    void itemsApi.categories(org).then((r) => r.status === 200 && setCategories(r.body.results));
    void stockApi.locations(org).then((r) => r.status === 200 && setLocations(r.body.results));
    void contactsApi
      .list(org, { role: "customer", status: "active" })
      .then((r) => r.status === 200 && setCustomers(r.body.results));
    void priceListsApi.list(org).then((r) => r.status === 200 && setPriceLists(r.body.results));
  }, [org]);

  const set = (patch: Partial<Filters>) => setFilters((all) => ({ ...all, ...patch }));
  const refresh = async () => {
    setRefreshing(true);
    const result = await analyticsApi.refresh(org);
    setRefreshing(false);
    setQueued(result.status === 202);
    if (result.status === 200) void load();
  };

  const metricLabel = fm(METRIC_LABELS[filters.metric]);
  const [direction, limit] = filters.shown.split(":") as ["top" | "bottom", string];
  const shownLabel = fm(direction === "top" ? am.top : am.bottom, { count: Number(limit) });
  const date = (value: string) => formatDate(value, { locale });
  const money = (value: string | null) =>
    value === null ? fm(am.notApplicable) : formatMoney(value, { locale });
  const pick = (value: string) => (value === ALL ? "" : value);
  const option = (value: string, label: string) => ({ value, label });

  return (
    <main className="flex flex-col gap-4 p-6" data-best-sellers="">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(am.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(am.lead)}</p>
        </div>
        <div className="flex items-center gap-3">
          <p className="text-sm text-fg-muted" data-testid="as-of">
            {body?.as_of
              ? fm(am.asOf, { time: formatDateTime(body.as_of, { locale }) })
              : fm(am.notBuilt)}
          </p>
          <Button variant="secondary" onClick={() => void refresh()} loading={refreshing}>
            {refreshing ? fm(am.refreshing) : fm(am.refresh)}
          </Button>
        </div>
      </header>
      {queued ? (
        <p role="status" className="text-sm text-fg-muted">
          {fm(am.queued)}
        </p>
      ) : null}

      <section className="flex flex-wrap items-end gap-3 rounded-lg border border-border bg-surface-muted p-3">
        <Segmented<Metric>
          label={fm(am.metricLabel)}
          value={filters.metric}
          options={METRICS.map(
            (m) => option(m, fm(METRIC_LABELS[m])) as { value: Metric; label: string },
          )}
          onChange={(metric) => set({ metric })}
        />
        <Select
          aria-label={fm(am.period)}
          value={filters.preset}
          onValueChange={(value) => set({ preset: value as Preset | "custom" })}
          options={[
            ...PRESETS.map((p) => option(p, fm(PRESET_LABELS[p]))),
            option("custom", fm(am.presetCustom)),
          ]}
        />
        {filters.preset === "custom" ? (
          <>
            <label className="flex flex-col text-xs text-fg-muted">
              {fm(am.from)}
              <Input
                type="date"
                value={filters.from}
                onChange={(e) => set({ from: e.target.value })}
              />
            </label>
            <label className="flex flex-col text-xs text-fg-muted">
              {fm(am.to)}
              <Input type="date" value={filters.to} onChange={(e) => set({ to: e.target.value })} />
            </label>
          </>
        ) : null}
        <Select
          aria-label={fm(am.show)}
          value={filters.shown}
          onValueChange={(value) => set({ shown: value as Filters["shown"] })}
          options={SHOWN.map((s) => {
            const [d, n] = s.split(":");
            return option(s, fm(d === "top" ? am.top : am.bottom, { count: Number(n) }));
          })}
        />
        <Segmented<"chart" | "table">
          label={fm(am.viewLabel)}
          value={view}
          options={
            [option("chart", fm(am.viewChart)), option("table", fm(am.viewTable))] as {
              value: "chart" | "table";
              label: string;
            }[]
          }
          onChange={setView}
        />
      </section>
      <section className="flex flex-wrap gap-3" aria-label={fm(am.filters)}>
        <Select
          aria-label={fm(am.itemType)}
          value={filters.item_type || ALL}
          onValueChange={(value) => set({ item_type: pick(value) as ItemType | "" })}
          options={[
            option(ALL, fm(am.allTypes)),
            ...(["tracked", "untracked", "service"] as ItemType[]).map((t) =>
              option(t, fm(TYPE_LABELS[t])),
            ),
          ]}
        />
        {categories.length ? (
          <Select
            aria-label={fm(am.category)}
            value={filters.category || ALL}
            onValueChange={(value) => set({ category: pick(value) })}
            options={[
              option(ALL, fm(am.allCategories)),
              ...categories.map((c) => option(c.id, c.full_name)),
            ]}
          />
        ) : null}
        {locations.length ? (
          <Select
            aria-label={fm(am.location)}
            value={filters.location || ALL}
            onValueChange={(value) => set({ location: pick(value) })}
            options={[
              option(ALL, fm(am.allLocations)),
              ...locations.map((l) => option(l.id, `${l.code} · ${l.name}`)),
            ]}
          />
        ) : null}
        {customers.length ? (
          <Select
            aria-label={fm(am.customer)}
            value={filters.customer || ALL}
            onValueChange={(value) => set({ customer: pick(value) })}
            options={[
              option(ALL, fm(am.allCustomers)),
              ...customers.map((c) => option(c.id, c.display_name)),
            ]}
          />
        ) : null}
        {priceLists.length ? (
          <Select
            aria-label={fm(am.priceList)}
            value={filters.price_list || ALL}
            onValueChange={(value) => set({ price_list: pick(value) })}
            options={[
              option(ALL, fm(am.allPriceLists)),
              ...priceLists.map((p) => option(p.id, p.name)),
            ]}
          />
        ) : null}
      </section>

      {failed ? (
        <ErrorState
          title={fm(am.loadError)}
          retryLabel={fm(am.retry)}
          onRetry={() => void load()}
        />
      ) : body === null ? null : body.rows.length === 0 ? (
        <EmptyState
          title={fm(am.emptyTitle)}
          body={fm(am.emptyBody)}
          actions={[
            <Button key="12" variant="secondary" onClick={() => set({ preset: "last_12_months" })}>
              {fm(am.emptyAction)}
            </Button>,
          ]}
        />
      ) : (
        <div className="grid gap-4 lg:grid-cols-[1fr_20rem]">
          <section
            className="rounded-lg border border-border p-4"
            aria-labelledby="best-sellers-title"
          >
            <h2 id="best-sellers-title" className="text-base font-semibold">
              {fm(am.titleWithPeriod, {
                title: fm(am.chartTitle, { metric: metricLabel, direction: shownLabel }),
                period: fm(am.periodRange, {
                  from: date(body.period.from),
                  to: date(body.period.to),
                }),
              })}
            </h2>
            <p className="mb-3 text-xs text-fg-muted">
              {fm(am.compared, { from: date(body.previous.from), to: date(body.previous.to) })}
            </p>
            {view === "chart" ? (
              <BestSellersChart
                rows={body.rows}
                label={fm(am.chartLabel, {
                  metric: metricLabel,
                  from: date(body.period.from),
                  to: date(body.period.to),
                })}
                formatValue={(value) =>
                  filters.metric === "qty"
                    ? formatNumber(String(value), { locale })
                    : filters.metric === "margin_pct"
                      ? fm(am.percent, { value: formatNumber(String(value), { locale }) })
                      : formatMoney(String(value), { locale })
                }
                formatAxis={(value) =>
                  filters.metric === "qty" || filters.metric === "margin_pct"
                    ? formatNumber(String(value), { locale, maximumFractionDigits: 1 })
                    : formatAxisMoney(value, locale)
                }
                tooltip={(row) =>
                  fm(am.barTooltip, {
                    rank: row.rank,
                    value: metricText(row, filters.metric, locale, fm),
                  })
                }
                onSelect={setDrill}
              />
            ) : null}
            <div className="relative overflow-x-auto" data-table-scroll="">
              <table
                className={view === "chart" ? "mt-4 w-full text-sm" : "w-full text-sm"}
                data-testid="rankings-table"
              >
                <caption className="sr-only">
                  {fm(am.chartTitle, { metric: metricLabel, direction: shownLabel })}
                </caption>
                <thead>
                  <tr className="text-fg-muted">
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(am.rank)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(am.change)}
                    </th>
                    <th scope="col" className="py-1 text-start font-medium">
                      {fm(am.item)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(am.qty)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(am.revenue)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(am.cogs)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(am.margin)}
                    </th>
                    <th scope="col" className="py-1 text-end font-medium">
                      {fm(am.marginPct)}
                    </th>
                    <th scope="col" className="py-1 text-center font-medium">
                      {fm(am.abc)}
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {body.rows.map((row) => (
                    <tr
                      key={row.item.id ?? row.item.code}
                      className="border-t border-border"
                      data-rank={row.rank}
                    >
                      <td className="py-1.5 font-semibold tabular-nums">{row.rank}</td>
                      <td className="py-1.5">
                        <Movement movement={row.movement} fm={fm} />
                      </td>
                      <td className="py-1.5">
                        <button
                          type="button"
                          className="text-start text-fg-accent underline"
                          aria-label={fm(am.drill, { item: `${row.item.code} ${row.item.name}` })}
                          onClick={() => setDrill(row)}
                        >
                          {row.item.code} {row.item.name}
                        </button>
                      </td>
                      <td className="py-1.5 text-end tabular-nums">
                        {formatNumber(row.qty, { locale })}
                      </td>
                      <td className="py-1.5 text-end tabular-nums">{money(row.revenue)}</td>
                      <td className="py-1.5 text-end tabular-nums">{money(row.cogs)}</td>
                      <td className="py-1.5 text-end tabular-nums">{money(row.margin)}</td>
                      <td className="py-1.5 text-end tabular-nums">
                        {row.margin_pct === null
                          ? fm(am.notApplicable)
                          : fm(am.percent, { value: formatNumber(row.margin_pct, { locale }) })}
                      </td>
                      <td className="py-1.5 text-center">
                        <AbcChip letter={row.abc} fm={fm} />
                      </td>
                    </tr>
                  ))}
                </tbody>
                <tfoot>
                  <tr className="border-t-2 border-border font-semibold">
                    <td colSpan={3} className="py-1.5">
                      {fm(am.total, { count: body.totals.items })}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">
                      {formatNumber(body.totals.qty, { locale })}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">{money(body.totals.revenue)}</td>
                    <td colSpan={4} />
                  </tr>
                </tfoot>
              </table>
            </div>
            <div className="mt-3 flex flex-wrap items-center justify-between gap-3">
              <p className="text-xs text-fg-muted">{fm(am.notApplicableHelp)}</p>
              <div className="flex gap-2">
                <Button asChild variant="secondary" size="sm">
                  <a href={analyticsApi.exportUrl(org, params, "csv")} download>
                    {fm(am.exportCsv)}
                  </a>
                </Button>
                <Button asChild variant="secondary" size="sm">
                  <a href={analyticsApi.exportUrl(org, params, "xlsx")} download>
                    {fm(am.exportXlsx)}
                  </a>
                </Button>
              </div>
            </div>
          </section>
          <aside className="rounded-lg border border-border p-4" aria-labelledby="abc-title">
            <h2 id="abc-title" className="text-base font-semibold">
              {fm(am.abcTitle)}
            </h2>
            <ul className="mt-3 flex flex-col gap-3">
              {(["A", "B", "C"] as const).map((letter) => {
                const part = body.abc.summary[letter];
                const threshold = body.abc.thresholds[letter.toLowerCase() as "a" | "b" | "c"];
                return (
                  <li key={letter} className="flex items-start gap-2" data-abc={letter}>
                    <AbcChip letter={letter} fm={fm} />
                    <div className="text-sm">
                      <p className="font-medium">
                        {fm(am.abcLine, {
                          threshold: formatNumber(threshold, { locale }),
                          items: part.items,
                        })}
                      </p>
                      <p className="text-fg-muted">
                        {fm(am.abcShare, {
                          revenue: formatMoney(part.revenue, { locale }),
                          share: formatNumber(part.share, { locale }),
                        })}
                      </p>
                    </div>
                  </li>
                );
              })}
            </ul>
            <p className="mt-3 text-xs text-fg-muted">
              {fm(am.abcThresholds, {
                a: formatNumber(body.abc.thresholds.a, { locale }),
                b: formatNumber(body.abc.thresholds.b, { locale }),
                c: formatNumber(body.abc.thresholds.c, { locale }),
              })}
            </p>
          </aside>
        </div>
      )}
      <LinesDrawer org={org} row={drill} params={params} onClose={() => setDrill(null)} />
    </main>
  );
}
