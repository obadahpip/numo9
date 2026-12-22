"use client";

/**
 * Margins & pricing (H-12-T11, wireframes H-12.1 and H-12.2), `/o/:org/inventory/analytics/margins`:
 * for a period (the analytics presets or custom dates) and a grouping (SKU, category, location,
 * customer) the pivot of units, revenue, COGS ("n/a" for items without a cost), gross profit, GM %,
 * variable costs, contribution margin, CM % and CM per unit with a sticky totals bar; category rows
 * drill into their SKUs (▸ / ▾ buttons with `aria-expanded`); the contribution waterfall revenue →
 * COGS → gross profit → each variable cost → CM as a chart (bars with their values and "−" labels,
 * a text summary) or as the table alternative with the same figures; the formula versions used;
 * "New scenario" for the SKUs shown (or the category opened).
 */
import {
  Badge,
  Button,
  EmptyState,
  ErrorState,
  formatMoney,
  formatNumber,
  Input,
  Select,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Fragment, useCallback, useEffect, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import {
  GROUPS,
  PRESETS,
  pricingApi,
  type MarginGroup,
  type MarginParams,
  type MarginRow,
  type Margins,
  type Preset,
  type Refusal,
  type Scenario,
  type WaterfallStep,
} from "./pricingApi";
import { pm } from "./pricingMessages";

type Fm = ReturnType<typeof useFormatMessage>;

const PRESET_LABELS: Record<Preset, MessageDescriptor> = {
  this_month: pm.preset_this_month,
  last_month: pm.preset_last_month,
  this_quarter: pm.preset_this_quarter,
  last_quarter: pm.preset_last_quarter,
  ytd: pm.preset_ytd,
  last_90_days: pm.preset_last_90_days,
  last_12_months: pm.preset_last_12_months,
};
const GROUP_LABELS: Record<MarginGroup, MessageDescriptor> = {
  sku: pm.group_sku,
  category: pm.group_category,
  location: pm.group_location,
  customer: pm.group_customer,
};
export const STEP_LABELS: Record<WaterfallStep, MessageDescriptor> = {
  revenue: pm.step_revenue,
  cogs: pm.step_cogs,
  gross_profit: pm.step_gross_profit,
  freight_out: pm.step_freight_out,
  commission: pm.step_commission,
  payment_processing: pm.step_payment_processing,
  packaging: pm.step_packaging,
  other: pm.step_other,
  contribution_margin: pm.step_contribution_margin,
};
const CUSTOM = "custom";

function omit<V>(all: Record<string, V>, key: string): Record<string, V> {
  const next = { ...all };
  delete next[key];
  return next;
}

export interface MarginFilters {
  preset: Preset | typeof CUSTOM;
  from: string;
  to: string;
  group: MarginGroup;
}

export function marginParams(
  filters: MarginFilters,
  extra: Partial<MarginParams> = {},
): MarginParams {
  const period =
    filters.preset === CUSTOM ? { from: filters.from, to: filters.to } : { preset: filters.preset };
  return { ...period, group: filters.group, ...extra };
}

/** The label of a pivot row: code and name, or the words for an empty group. */
export function rowLabel(row: MarginRow, group: MarginGroup, fm: Fm): string {
  if (!row.key) return fm(group === "category" ? pm.noCategory : pm.noLocation);
  return [row.code, row.name].filter(Boolean).join(" ");
}

function useMoney() {
  const locale = useLocale() as AppLocale;
  return {
    locale,
    money: (value: string | null | undefined) =>
      value === null || value === undefined ? "" : formatMoney(value, { locale }),
    number: (value: string) => formatNumber(value, { locale }),
  };
}

function Figures({ row, nested }: Readonly<{ row: MarginRow; nested?: boolean }>) {
  const fm = useFormatMessage();
  const { money, number } = useMoney();
  const pct = (value: string | null) =>
    value === null ? fm(pm.notDefined) : fm(pm.percent, { value });
  const cell = "px-3 py-2 text-end tabular-nums";
  return (
    <>
      <td className={cell}>{number(row.units)}</td>
      <td className={cell}>{money(row.revenue)}</td>
      <td className={cell}>{row.cogs === null ? fm(pm.notAvailable) : money(row.cogs)}</td>
      <td className={cell}>{money(row.gross_profit)}</td>
      <td className={cell}>{pct(row.gm_pct)}</td>
      <td className={cell}>{money(row.variable_costs)}</td>
      <td className={`${cell} ${nested ? "" : "font-semibold"}`}>{money(row.cm)}</td>
      <td className={cell}>{pct(row.cm_pct)}</td>
      <td className={cell}>
        {row.cm_per_unit === null ? fm(pm.notDefined) : money(row.cm_per_unit)}
      </td>
    </>
  );
}

export function Waterfall({ body }: Readonly<{ body: Margins }>) {
  const fm = useFormatMessage();
  const { money } = useMoney();
  const steps = body.waterfall;
  const top = Math.max(1, ...steps.map((s) => Math.abs(Number(s.amount))));
  const height = 220;
  const scale = (value: number) => (Math.abs(value) / top) * height;
  let running = 0;
  const bars = steps.map((step) => {
    const amount = Number(step.amount);
    let from: number;
    let to: number;
    if (step.kind === "total") {
      from = 0;
      to = amount;
      running = amount;
    } else {
      from = running;
      to = running + amount;
      running = to;
    }
    const label = fm(STEP_LABELS[step.step]);
    return { ...step, low: Math.min(from, to), high: Math.max(from, to), label };
  });
  return (
    <figure className="flex flex-col gap-2" data-testid="waterfall">
      <figcaption className="sr-only">
        {fm(pm.waterfallSummary, {
          revenue: money(body.totals.revenue),
          cm: money(body.totals.cm),
        })}
      </figcaption>
      <ol className="flex items-end gap-3 overflow-x-auto" aria-label={fm(pm.waterfallTitle)}>
        {bars.map((bar) => (
          <li key={bar.step} className="flex w-24 shrink-0 flex-col items-center text-xs">
            <span className="mb-1 font-semibold tabular-nums">
              {bar.kind === "cost"
                ? fm(pm.costLabel, { label: money(String(Math.abs(Number(bar.amount)))) })
                : money(bar.amount)}
            </span>
            <span aria-hidden="true" className="relative w-16" style={{ height: `${height}px` }}>
              <span
                data-kind={bar.kind}
                className={`absolute inset-x-0 rounded-sm ${
                  bar.kind === "cost" ? "bg-danger" : "bg-fg-muted"
                }`}
                style={{
                  bottom: `${scale(Math.max(0, bar.low))}px`,
                  height: `${Math.max(2, scale(bar.high - bar.low))}px`,
                }}
              />
            </span>
            <span className="mt-1 text-center text-fg-muted">
              {bar.kind === "cost" ? fm(pm.costLabel, { label: bar.label }) : bar.label}
            </span>
          </li>
        ))}
      </ol>
    </figure>
  );
}

export function WaterfallTable({ body }: Readonly<{ body: Margins }>) {
  const fm = useFormatMessage();
  const { money } = useMoney();
  const revenue = Number(body.totals.revenue);
  return (
    <div className="relative overflow-x-auto" data-table-scroll="">
      <table className="w-full text-sm" data-testid="waterfall-table">
        <caption className="sr-only">{fm(pm.waterfallTitle)}</caption>
        <thead>
          <tr className="text-fg-muted">
            <th scope="col" className="px-3 py-2 text-start">
              {fm(pm.colStep)}
            </th>
            <th scope="col" className="px-3 py-2 text-end">
              {fm(pm.colAmount)}
            </th>
            <th scope="col" className="px-3 py-2 text-end">
              {fm(pm.colShare)}
            </th>
          </tr>
        </thead>
        <tbody>
          {body.waterfall.map((step) => {
            const label = fm(STEP_LABELS[step.step]);
            const amount = Math.abs(Number(step.amount)).toFixed(2);
            const share = revenue
              ? ((Math.abs(Number(step.amount)) / revenue) * 100).toFixed(1)
              : "";
            return (
              <tr key={step.step} className="border-t border-border">
                <th scope="row" className="px-3 py-2 text-start font-normal">
                  {step.kind === "cost" ? fm(pm.costLabel, { label }) : label}
                </th>
                <td className="px-3 py-2 text-end tabular-nums">{money(amount)}</td>
                <td className="px-3 py-2 text-end tabular-nums">
                  {share ? fm(pm.percent, { value: share }) : fm(pm.notDefined)}
                </td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  );
}

export function MarginsPricing({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const router = useRouter();
  const { money, number } = useMoney();
  const [filters, setFilters] = useState<MarginFilters>({
    preset: "this_quarter",
    from: "",
    to: "",
    group: "category",
  });
  const [body, setBody] = useState<Margins | null>(null);
  const [error, setError] = useState("");
  const [view, setView] = useState<"chart" | "table">("chart");
  const [open, setOpen] = useState<Record<string, MarginRow[] | "loading">>({});
  const [notice, setNotice] = useState("");

  const load = useCallback(async () => {
    if (filters.preset === CUSTOM && (!filters.from || !filters.to)) return;
    setError("");
    const result = await pricingApi.margins(org, marginParams(filters));
    if (result.status === 200) {
      setBody(result.body as Margins);
      setOpen({});
    } else setError((result.body as Refusal | null)?.detail || fm(pm.failed));
  }, [org, filters, fm]);

  useEffect(() => {
    void load();
  }, [load]);

  const drill = async (row: MarginRow) => {
    const key = row.key ?? "";
    if (open[key]) {
      setOpen((all) => omit(all, key));
      return;
    }
    setOpen((all) => ({ ...all, [key]: "loading" }));
    const result = await pricingApi.margins(
      org,
      marginParams({ ...filters, group: "sku" }, { category: key }),
    );
    if (result.status === 200) {
      const rows = (result.body as Margins).rows;
      setOpen((all) => ({ ...all, [key]: rows }));
    } else setOpen((all) => omit(all, key));
  };

  const newScenario = async () => {
    if (!body) return;
    const opened = Object.entries(open).find(([, rows]) => Array.isArray(rows));
    const request =
      body.group === "sku"
        ? { items: body.rows.map((r) => r.key).filter((k): k is string => Boolean(k)) }
        : opened
          ? { category: opened[0] }
          : null;
    if (!request) {
      setFilters((f) => ({ ...f, group: "sku" }));
      return;
    }
    const result = await pricingApi.create(org, {
      name: fm(pm.title),
      baseline_from: body.period.from,
      baseline_to: body.period.to,
      ...request,
    });
    if (result.status === 201) {
      router.push(`/o/${org}/inventory/pricing/scenarios/${(result.body as Scenario).id}`);
    } else setNotice((result.body as Refusal | null)?.detail || fm(pm.failed));
  };

  const totals = body?.totals;
  const pct = (value: string | null | undefined) =>
    value === null || value === undefined ? fm(pm.notDefined) : fm(pm.percent, { value });
  const headers: MessageDescriptor[] = [
    pm.colUnits, pm.colRevenue, pm.colCogs, pm.colGp, pm.colGm, pm.colVariable, pm.colCm,
    pm.colCmPct, pm.colCmUnit,
  ]; // prettier-ignore

  return (
    <main className="flex flex-col gap-4 p-6" data-margins-pricing="">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(pm.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(pm.lead)}</p>
        </div>
        <div className="flex gap-2">
          <Button variant="secondary" asChild>
            <Link href={`/o/${org}/inventory/pricing/scenarios`}>{fm(pm.scenarios)}</Link>
          </Button>
          <Button onClick={() => void newScenario()} disabled={!body?.rows.length}>
            {fm(pm.newScenario)}
          </Button>
        </div>
      </header>

      <section className="flex flex-wrap items-end gap-4" aria-label={fm(pm.period)}>
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-semibold text-fg-muted">{fm(pm.period)}</span>
          <Select
            aria-label={fm(pm.period)}
            value={filters.preset}
            onValueChange={(value) =>
              setFilters((f) => ({ ...f, preset: value as MarginFilters["preset"] }))
            }
            options={[
              ...PRESETS.map((p) => ({ value: p, label: fm(PRESET_LABELS[p]) })),
              { value: CUSTOM, label: fm(pm.custom) },
            ]}
          />
        </label>
        {filters.preset === CUSTOM ? (
          <>
            <label className="flex flex-col gap-1 text-sm">
              <span className="font-semibold text-fg-muted">{fm(pm.from)}</span>
              <Input
                type="date"
                value={filters.from}
                onChange={(e) => setFilters((f) => ({ ...f, from: e.target.value }))}
              />
            </label>
            <label className="flex flex-col gap-1 text-sm">
              <span className="font-semibold text-fg-muted">{fm(pm.to)}</span>
              <Input
                type="date"
                value={filters.to}
                onChange={(e) => setFilters((f) => ({ ...f, to: e.target.value }))}
              />
            </label>
          </>
        ) : null}
        <div role="group" aria-label={fm(pm.groupBy)} className="flex gap-1">
          {GROUPS.map((group) => (
            <Button
              key={group}
              size="sm"
              variant={filters.group === group ? "primary" : "secondary"}
              aria-pressed={filters.group === group}
              onClick={() => setFilters((f) => ({ ...f, group }))}
            >
              {fm(GROUP_LABELS[group])}
            </Button>
          ))}
        </div>
        {body ? (
          <p className="text-sm text-fg-muted" data-testid="period">
            {fm(pm.periodRange, { from: body.period.from, to: body.period.to })}
          </p>
        ) : null}
      </section>

      {notice ? (
        <p role="status" className="rounded-md bg-surface-muted p-3 text-sm">
          {notice}
        </p>
      ) : null}

      {error ? (
        <ErrorState
          title={fm(pm.failed)}
          body={error}
          retryLabel={fm(pm.retry)}
          onRetry={() => void load()}
        />
      ) : !body ? (
        <p role="status">{fm(pm.loading)}</p>
      ) : !body.rows.length ? (
        <EmptyState title={fm(pm.emptyTitle)} body={fm(pm.emptyBody)} />
      ) : (
        <>
          <div className="overflow-x-auto rounded-md border border-border">
            <table className="w-full text-sm" data-testid="margins-table">
              <caption className="sr-only">{fm(pm.title)}</caption>
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="px-3 py-2 text-start">
                    {fm(GROUP_LABELS[body.group])}
                  </th>
                  {headers.map((h) => (
                    <th key={h.id} scope="col" className="px-3 py-2 text-end">
                      {fm(h)}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {body.rows.map((row) => {
                  const label = rowLabel(row, body.group, fm);
                  const key = row.key ?? "";
                  const children = open[key];
                  const canDrill = body.group === "category" && Boolean(row.key);
                  return (
                    <Fragment key={key || "none"}>
                      <tr className="border-t border-border" data-row={key}>
                        <th scope="row" className="px-3 py-2 text-start font-medium">
                          {canDrill ? (
                            <button
                              type="button"
                              className="me-1 rounded px-1 hover:bg-surface-muted"
                              aria-expanded={Boolean(children)}
                              aria-label={fm(children ? pm.drillClose : pm.drillOpen, {
                                name: label,
                              })}
                              onClick={() => void drill(row)}
                            >
                              <span aria-hidden="true">
                                {fm(children ? pm.glyphOpen : pm.glyphClosed)}
                              </span>
                            </button>
                          ) : null}
                          {body.group === "sku" && row.key ? (
                            <Link
                              href={`/o/${org}/inventory/items/${row.key}`}
                              className="text-link"
                            >
                              {label}
                            </Link>
                          ) : (
                            label
                          )}
                          {row.costed || body.group !== "sku" ? null : (
                            <Badge tone="neutral" className="ms-2">
                              {fm(pm.notAvailable)}
                            </Badge>
                          )}
                        </th>
                        <Figures row={row} />
                      </tr>
                      {Array.isArray(children)
                        ? children.map((child) => (
                            <tr
                              key={`${key}-${child.key}`}
                              className="border-t border-border bg-surface-muted"
                              data-child={child.key ?? ""}
                            >
                              <th scope="row" className="px-3 py-2 ps-10 text-start font-normal">
                                {rowLabel(child, "sku", fm)}
                              </th>
                              <Figures row={child} nested />
                            </tr>
                          ))
                        : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
          {totals ? (
            <p
              className="sticky bottom-0 z-10 rounded-md bg-fg p-3 text-sm font-semibold text-surface"
              data-testid="totals"
            >
              {fm(pm.totals, {
                units: number(totals.units),
                revenue: money(totals.revenue),
                cogs: money(totals.cogs ?? "0"),
                gp: money(totals.gross_profit),
                gm: pct(totals.gm_pct),
                variable: money(totals.variable_costs),
                cm: money(totals.cm),
                cmPct: pct(totals.cm_pct),
                cmUnit: totals.cm_per_unit === null ? fm(pm.notDefined) : money(totals.cm_per_unit),
              })}
            </p>
          ) : null}
          <p className="text-xs text-fg-muted">{fm(pm.definition)}</p>
          <p className="text-xs text-fg-muted" data-testid="formulas">
            {fm(pm.formulas, {
              list: Object.values(body.formulas)
                .map((f) =>
                  fm(pm.formulaRef, {
                    key: f.key,
                    version: f.version,
                    isDefault: f.is_default ? "true" : "false",
                  }),
                )
                .join(" · "),
            })}
          </p>

          <section className="flex flex-col gap-2 rounded-md border border-border p-4">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-lg font-semibold">{fm(pm.waterfallTitle)}</h2>
              <div role="group" aria-label={fm(pm.waterfallTitle)} className="flex gap-1">
                {(["chart", "table"] as const).map((kind) => (
                  <Button
                    key={kind}
                    size="sm"
                    variant={view === kind ? "primary" : "secondary"}
                    aria-pressed={view === kind}
                    onClick={() => setView(kind)}
                  >
                    {fm(kind === "chart" ? pm.viewChart : pm.viewTable)}
                  </Button>
                ))}
              </div>
            </div>
            {view === "chart" ? <Waterfall body={body} /> : <WaterfallTable body={body} />}
          </section>
        </>
      )}
    </main>
  );
}
