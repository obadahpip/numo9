"use client";

/**
 * Management KPIs (H-13-T09, wireframes H-13.1 … H-13.4) at `/o/:org/reports/kpis`: the KPIs of a
 * group in sections (Profitability / Efficiency / Risk for Inventory), each a tile with its value
 * in its unit, the change against the compare period (percentage points for % KPIs), a sparkline
 * of the last 6 periods (decorative: the numbers are in the details' table), the threshold chip in
 * words (colour only repeats them) and the "Default formula" badge while Numo9's default applies.
 * n/a tiles say why and offer the fix ("Map cost accounts" for people who may manage). A tile
 * opens the details drawer: formula with key, version and source note, period and compare values,
 * a 12-period trend chart with its table, the inputs table (data source with a link to its report,
 * period and compare values), the threshold editor and the detail export. Controls: period preset
 * or custom dates, compare mode, group (when there are several), "figures as of", Cost accounts
 * (the T07 card in a dialog) and PDF / XLSX export. Without the group's product the API's 402
 * shows the locked panel. One column at 375 px.
 */
import {
  Badge,
  Button,
  Dialog,
  Drawer,
  ErrorState,
  intlLocale,
  SkeletonText,
  type AppLocale,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import { useCallback, useEffect, useId, useState } from "react";

import { decisionFromError, GatedPanel } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";

import { CostAccountsCard } from "./CostAccountsCard";
import {
  COMPARES,
  kpiApi,
  PRESETS,
  type CompareMode,
  type KpiGrid,
  type KpiParams,
  type KpiRefusal,
  type KpiRow,
  type Preset,
} from "./kpiApi";
import { km } from "./kpiMessages";

type Fm = ReturnType<typeof useFormatMessage>;

const SELECT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const INPUT = "min-h-11 rounded-md border border-border bg-surface px-2 text-sm text-fg";
const CHIP_TONES = { on_target: "success", watch: "warning", alert: "danger" } as const;

/** A decimal string in the locale with exactly `decimals` digits. */
export function formatKpiNumber(value: string, decimals: number, locale: AppLocale): string {
  return new Intl.NumberFormat(intlLocale(locale), {
    minimumFractionDigits: decimals,
    maximumFractionDigits: decimals,
  }).format(value as unknown as number);
}

/** A KPI value with its unit (`38.4 %`, `1.84 ×`, `54.5 days`, `6`, `$1,250.00`) or n/a. */
export function formatKpiValue(
  row: Pick<KpiRow, "unit" | "decimals">,
  value: string | null | undefined,
  locale: AppLocale,
  fm: Fm,
): string {
  if (value === null || value === undefined) return fm(km.na);
  if (row.unit === "currency") {
    return new Intl.NumberFormat(intlLocale(locale), {
      style: "currency",
      currency: "CAD",
      minimumFractionDigits: row.decimals,
      maximumFractionDigits: row.decimals,
    }).format(value as unknown as number);
  }
  return fm(km.value, { unit: row.unit, value: formatKpiNumber(value, row.decimals, locale) });
}

function changeText(row: KpiRow, locale: AppLocale, fm: Fm): string {
  if (!row.compare) return "";
  if (row.compare.value === null) return fm(km.compareNa, { reason: row.compare.message });
  if (row.change === null) return "";
  const amount = Number(row.change);
  const magnitude = formatKpiNumber(row.change.replace(/^-/, ""), row.decimals, locale);
  const shown =
    row.unit === "percent"
      ? fm(km.points, { value: magnitude })
      : formatKpiValue(row, row.change.replace(/^-/, ""), locale, fm);
  return fm(km.change, {
    direction: amount > 0 ? "up" : amount < 0 ? "down" : "same",
    change: shown,
    compare: formatKpiValue(row, row.compare.value, locale, fm),
  });
}

function StatusChip({ row, fm, locale }: { row: KpiRow; fm: Fm; locale: AppLocale }) {
  if (!row.status || !row.threshold) return null;
  return (
    <Badge tone={CHIP_TONES[row.status]} className="w-fit" data-kpi-status={row.status}>
      {fm(km.status, {
        status: row.status,
        direction: row.direction,
        target: formatKpiValue(row, row.threshold.target, locale, fm),
        alert: formatKpiValue(row, row.threshold.alert, locale, fm),
      })}
    </Badge>
  );
}

/** Decorative sparkline (the values are in the details' trend table). */
function Sparkline({
  values,
  width = 120,
  height = 32,
}: {
  values: (string | null)[];
  width?: number;
  height?: number;
}) {
  const points = values.map((v, i) => [i, v === null ? null : Number(v)] as const);
  const known = points.filter((p): p is readonly [number, number] => p[1] !== null);
  if (known.length < 2) return null;
  const ys = known.map((p) => p[1]);
  const low = Math.min(...ys);
  const high = Math.max(...ys);
  const step = width / Math.max(values.length - 1, 1);
  const path = known
    .map(
      ([i, y]) =>
        `${(i * step).toFixed(1)},${(height - ((y - low) / (high - low || 1)) * height).toFixed(1)}`,
    )
    .join(" ");
  return (
    <svg
      width={width}
      height={height}
      viewBox={`0 0 ${width} ${height}`}
      aria-hidden="true"
      className="shrink-0 text-fg-muted"
    >
      <polyline points={path} fill="none" stroke="currentColor" strokeWidth="1.5" />
    </svg>
  );
}

function KpiTile({
  row,
  fm,
  locale,
  canManage,
  onOpen,
  onMapCosts,
}: {
  row: KpiRow;
  fm: Fm;
  locale: AppLocale;
  canManage: boolean;
  onOpen: () => void;
  onMapCosts: () => void;
}) {
  const change = changeText(row, locale, fm);
  return (
    <li
      className="flex flex-col gap-2 rounded-lg border border-border bg-surface p-4"
      data-kpi={row.key}
    >
      <button
        type="button"
        onClick={onOpen}
        aria-label={fm(km.open, { name: row.name })}
        className="flex flex-col gap-2 text-start focus-visible:outline-2"
      >
        <span className="text-sm font-semibold text-fg">{row.name}</span>
        <span className="flex items-end justify-between gap-3">
          <span
            className={`text-2xl font-semibold tracking-tight tabular-nums ${row.value === null ? "text-fg-muted" : "text-fg"}`}
            data-kpi-value=""
          >
            {formatKpiValue(row, row.value, locale, fm)}
          </span>
          <span className="hidden min-[400px]:block">
            <Sparkline values={row.trend.map((t) => t.value)} />
          </span>
        </span>
        {row.value === null ? (
          <span className="text-sm text-fg" data-kpi-reason={row.reason ?? ""}>
            {row.message}
          </span>
        ) : change ? (
          <span className="text-sm text-fg-muted" data-kpi-change="">
            {change}
          </span>
        ) : null}
      </button>
      <StatusChip row={row} fm={fm} locale={locale} />
      <div className="flex flex-wrap items-center justify-between gap-2">
        {row.action === "map_costs" && canManage ? (
          <button
            type="button"
            className="text-sm font-semibold text-fg-accent underline"
            onClick={onMapCosts}
          >
            {fm(km.mapCosts)}
          </button>
        ) : (
          <span />
        )}
        {row.default_formula ? <Badge>{fm(km.defaultFormula)}</Badge> : null}
      </div>
    </li>
  );
}

function ThresholdEditor({
  org,
  row,
  canManage,
  fm,
  locale,
  onChanged,
}: {
  org: string;
  row: KpiRow;
  canManage: boolean;
  fm: Fm;
  locale: AppLocale;
  onChanged: () => void;
}) {
  const ids = useId();
  const [target, setTarget] = useState(row.threshold?.target ?? "");
  const [alert, setAlert] = useState(row.threshold?.alert ?? "");
  const [error, setError] = useState<KpiRefusal | null>(null);
  const [status, setStatus] = useState("");
  if (!canManage) {
    return (
      <p className="text-sm text-fg-muted">
        {row.threshold
          ? fm(km.thresholdReadOnly, {
              target: formatKpiValue(row, row.threshold.target, locale, fm),
              alert: formatKpiValue(row, row.threshold.alert, locale, fm),
            })
          : fm(km.noThreshold)}
      </p>
    );
  }
  const save = async () => {
    setError(null);
    setStatus("");
    const r = await kpiApi.setThreshold(org, row.key, { target, alert });
    if (r.status === 200) {
      setStatus(fm(km.thresholdSaved));
      onChanged();
      return;
    }
    setError((r.body as KpiRefusal | null) ?? { detail: fm(km.unavailable) });
  };
  const remove = async () => {
    setError(null);
    const r = await kpiApi.removeThreshold(org, row.key);
    if (r.status === 204) {
      setTarget("");
      setAlert("");
      setStatus(fm(km.thresholdRemoved));
      onChanged();
    }
  };
  const field = (name: "target" | "alert", value: string, set: (v: string) => void) => {
    const id = `${ids}-${name}`;
    const wrong = error?.field === name;
    return (
      <div className="flex flex-col gap-1">
        <label htmlFor={id} className="text-sm font-semibold text-fg">
          {fm(km[name])}
        </label>
        <input
          id={id}
          inputMode="decimal"
          className={INPUT}
          value={value}
          aria-invalid={wrong ? true : undefined}
          aria-describedby={wrong ? `${id}-error` : undefined}
          onChange={(e) => set(e.target.value)}
        />
        {wrong ? (
          <span id={`${id}-error`} className="text-sm text-fg-danger">
            {error?.detail}
          </span>
        ) : null}
      </div>
    );
  };
  return (
    <div className="flex flex-col gap-3" data-threshold-editor="">
      <p className="text-sm text-fg-muted">{fm(km.directionHelp, { direction: row.direction })}</p>
      <div className="flex flex-wrap gap-4">
        {field("target", target, setTarget)}
        {field("alert", alert, setAlert)}
      </div>
      {error && !error.field ? (
        <p role="alert" className="text-sm text-fg-danger">
          {error.detail}
        </p>
      ) : null}
      {status ? (
        <p role="status" className="text-sm text-fg-success">
          {status}
        </p>
      ) : null}
      <div className="flex flex-wrap gap-2">
        <Button variant="primary" onClick={() => void save()}>
          {fm(km.saveThreshold)}
        </Button>
        {row.threshold ? (
          <Button variant="secondary" onClick={() => void remove()}>
            {fm(km.removeThreshold)}
          </Button>
        ) : null}
      </div>
    </div>
  );
}

function TrendChart({ row, fm }: { row: KpiRow; fm: Fm }) {
  return (
    <figure className="flex flex-col gap-1" aria-label={fm(km.trendLabel, { name: row.name })}>
      <Sparkline values={row.trend.map((t) => t.value)} width={480} height={120} />
    </figure>
  );
}

function KpiDetails({
  org,
  row,
  grid,
  params,
  fm,
  locale,
  onChanged,
}: {
  org: string;
  row: KpiRow;
  grid: KpiGrid;
  params: KpiParams;
  fm: Fm;
  locale: AppLocale;
  onChanged: () => void;
}) {
  const [detail, setDetail] = useState<KpiRow | null>(null);
  useEffect(() => {
    void kpiApi.detail(org, row.key, params).then((r) => {
      if (r.status === 200 && r.body.kpis[0]) setDetail(r.body.kpis[0]);
    });
  }, [org, row.key, params]);
  const shown = detail ?? row;
  const compareValues = new Map((shown.compare_inputs ?? []).map((i) => [i.name, i.value]));
  const range = (p: { from: string; to: string }) => fm(km.periodLine, { from: p.from, to: p.to });
  return (
    <div className="flex flex-col gap-5" data-kpi-details={row.key}>
      {shown.formula ? (
        <section className="flex flex-col gap-1">
          <h3 className="text-sm font-semibold text-fg">{fm(km.formula)}</h3>
          {shown.default_formula ? <Badge>{fm(km.defaultFormula)}</Badge> : null}
          <code className="rounded-md bg-surface-subtle px-2 py-1 text-sm">
            {shown.formula.expression}
          </code>
          <p className="text-sm text-fg-muted">{shown.description}</p>
          <p className="text-xs text-fg-muted">
            {fm(km.formulaVersion, {
              key: shown.formula.key,
              version: shown.formula.version,
              source: shown.formula.source_note,
            })}
          </p>
        </section>
      ) : null}
      <section className="flex flex-col gap-1">
        <p className="text-sm font-semibold text-fg">
          {fm(km.periodValue, {
            period: range(grid.period),
            value: formatKpiValue(shown, shown.value, locale, fm),
          })}
        </p>
        {grid.compare ? (
          <p className="text-sm text-fg-muted">
            {fm(km.periodValue, {
              period: range(grid.compare),
              value: formatKpiValue(shown, shown.compare?.value, locale, fm),
            })}
          </p>
        ) : null}
        {shown.value === null ? <p className="text-sm text-fg">{shown.message}</p> : null}
        <StatusChip row={shown} fm={fm} locale={locale} />
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-fg">{fm(km.trend)}</h3>
        <TrendChart row={shown} fm={fm} />
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm">
            <thead>
              <tr>
                <th className="text-start">{fm(km.periodColumn)}</th>
                <th className="text-end">{fm(km.valueColumn)}</th>
              </tr>
            </thead>
            <tbody>
              {shown.trend.map((point) => (
                <tr key={point.from}>
                  <td>{range(point)}</td>
                  <td className="text-end tabular-nums">
                    {formatKpiValue(shown, point.value, locale, fm)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-fg">{fm(km.inputs)}</h3>
        <div className="relative overflow-x-auto" data-table-scroll="">
          <table className="w-full text-sm" data-kpi-inputs="">
            <thead>
              <tr>
                <th className="text-start">{fm(km.symbol)}</th>
                <th className="text-start">{fm(km.source)}</th>
                <th className="text-end">{fm(km.thisPeriod)}</th>
                {grid.compare ? <th className="text-end">{fm(km.comparePeriod)}</th> : null}
              </tr>
            </thead>
            <tbody>
              {shown.inputs.map((input) => (
                <tr key={input.name}>
                  <td>{input.name}</td>
                  <td>
                    {input.href ? (
                      <a href={input.href} className="text-fg-accent underline">
                        {input.label}
                      </a>
                    ) : (
                      input.label
                    )}
                  </td>
                  <td className="text-end tabular-nums">{input.value ?? fm(km.na)}</td>
                  {grid.compare ? (
                    <td className="text-end tabular-nums">
                      {compareValues.get(input.name) ?? fm(km.na)}
                    </td>
                  ) : null}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
      <section className="flex flex-col gap-2">
        <h3 className="text-sm font-semibold text-fg">{fm(km.threshold)}</h3>
        <ThresholdEditor
          org={org}
          row={row}
          canManage={grid.can_manage}
          fm={fm}
          locale={locale}
          onChanged={onChanged}
        />
      </section>
      <a
        href={kpiApi.detailExportUrl(org, row.key, params)}
        className="text-sm text-fg-accent underline"
      >
        {fm(km.exportDetail)}
      </a>
    </div>
  );
}

export function KpiDashboard({
  org,
  initialGroup = "inventory",
}: Readonly<{ org: string; initialGroup?: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const [params, setParams] = useState<KpiParams>({
    group: initialGroup,
    preset: "this_quarter",
    compare: "previous",
  });
  const [custom, setCustom] = useState({ from: "", to: "" });
  const [grid, setGrid] = useState<KpiGrid | null>(null);
  const [failure, setFailure] = useState<{ status: number; body: unknown } | null>(null);
  const [open, setOpen] = useState<string | null>(null);
  const [costs, setCosts] = useState(false);
  const [refresh, setRefresh] = useState(0);

  const load = useCallback(() => {
    void kpiApi.grid(org, { ...params, trend: 6 }).then((r) => {
      if (r.status === 200) {
        setGrid(r.body);
        setFailure(null);
      } else {
        setFailure({ status: r.status, body: r.body });
      }
    });
  }, [org, params]);
  useEffect(load, [load, refresh]);

  const decision = failure?.status === 402 ? decisionFromError(failure.body) : null;
  const refusal = failure?.status === 400 ? (failure.body as KpiRefusal | null) : null;
  const current = grid?.kpis.find((k) => k.key === open) ?? null;
  const exportParams: KpiParams = { ...params };

  const choosePreset = (value: string) => {
    if (value === "custom") {
      setParams({
        group: params.group,
        compare: params.compare,
        ...(custom.from && custom.to ? custom : {}),
      });
      return;
    }
    setParams({ group: params.group, compare: params.compare, preset: value as Preset });
  };
  const presetValue = params.preset ?? "custom";

  return (
    <div className="flex flex-col gap-5" data-kpi-dashboard="">
      <div className="flex flex-col gap-1">
        <h1 className="page-title">{fm(km.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(km.intro)}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-period`} className="text-sm font-semibold text-fg-muted">
            {fm(km.period)}
          </label>
          <select
            id={`${ids}-period`}
            className={SELECT}
            value={presetValue}
            onChange={(e) => choosePreset(e.target.value)}
          >
            {[...PRESETS, "custom"].map((p) => (
              <option key={p} value={p}>
                {fm(km.preset, { preset: p })}
              </option>
            ))}
          </select>
        </div>
        {presetValue === "custom" ? (
          <>
            {(["from", "to"] as const).map((name) => (
              <div key={name} className="flex flex-col gap-1">
                <label htmlFor={`${ids}-${name}`} className="text-sm font-semibold text-fg-muted">
                  {fm(km[name])}
                </label>
                <input
                  id={`${ids}-${name}`}
                  type="date"
                  className={INPUT}
                  value={custom[name]}
                  onChange={(e) => {
                    const next = { ...custom, [name]: e.target.value };
                    setCustom(next);
                    if (next.from && next.to)
                      setParams({ group: params.group, compare: params.compare, ...next });
                  }}
                />
              </div>
            ))}
          </>
        ) : null}
        <div className="flex flex-col gap-1">
          <label htmlFor={`${ids}-compare`} className="text-sm font-semibold text-fg-muted">
            {fm(km.compare)}
          </label>
          <select
            id={`${ids}-compare`}
            className={SELECT}
            value={params.compare ?? "previous"}
            onChange={(e) => setParams({ ...params, compare: e.target.value as CompareMode })}
          >
            {COMPARES.map((mode) => (
              <option key={mode} value={mode}>
                {fm(km.compareMode, { mode })}
              </option>
            ))}
          </select>
        </div>
        {grid && grid.groups.length > 1 ? (
          <div className="flex flex-col gap-1">
            <label htmlFor={`${ids}-group`} className="text-sm font-semibold text-fg-muted">
              {fm(km.group)}
            </label>
            <select
              id={`${ids}-group`}
              className={SELECT}
              value={params.group}
              onChange={(e) => setParams({ ...params, group: e.target.value })}
            >
              {grid.groups.map((g) => (
                <option key={g.code} value={g.code}>
                  {g.label}
                </option>
              ))}
            </select>
          </div>
        ) : null}
        <div className="ms-auto flex flex-wrap items-center gap-2">
          {grid ? (
            <span className="text-sm text-fg-muted" data-kpi-as-of="">
              {fm(km.asOf, {
                time: new Intl.DateTimeFormat(intlLocale(locale), {
                  dateStyle: "medium",
                  timeStyle: "short",
                }).format(new Date(grid.computed_at)),
              })}
            </span>
          ) : null}
          {grid?.can_manage ? (
            <Button variant="secondary" onClick={() => setCosts(true)}>
              {fm(km.costAccounts)}
            </Button>
          ) : null}
          {grid ? (
            <>
              <a
                href={kpiApi.exportUrl(org, "pdf", exportParams)}
                className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
                aria-label={fm(km.exportLabel, { format: "PDF" })}
              >
                {fm(km.exportPdf)}
              </a>
              <a
                href={kpiApi.exportUrl(org, "xlsx", exportParams)}
                className="n9-press rounded-[0.8125rem] border border-border px-3 py-2 text-sm font-semibold bg-surface hover:border-tone-line hover:bg-surface-muted"
                aria-label={fm(km.exportLabel, { format: "XLSX" })}
              >
                {fm(km.exportXlsx)}
              </a>
            </>
          ) : null}
        </div>
      </div>
      {decision ? (
        <GatedPanel decision={decision} />
      ) : refusal ? (
        <p role="alert" className="text-sm text-fg-danger">
          {refusal.detail}
        </p>
      ) : failure ? (
        <ErrorState title={fm(km.unavailable)} retryLabel={fm(km.retry)} onRetry={load} />
      ) : !grid ? (
        <SkeletonText lines={6} />
      ) : grid.kpis.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(km.empty)}
        </p>
      ) : (
        grid.group.sections.map((section) => {
          const rows = grid.kpis.filter((k) => k.section === section.code);
          if (!rows.length) return null;
          return (
            <section
              key={section.code}
              aria-labelledby={`${ids}-${section.code}`}
              className="flex flex-col gap-3"
            >
              <h2 id={`${ids}-${section.code}`} className="text-lg font-semibold text-fg">
                {section.label}
              </h2>
              <ul className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
                {rows.map((row) => (
                  <KpiTile
                    key={row.key}
                    row={row}
                    fm={fm}
                    locale={locale}
                    canManage={grid.can_manage}
                    onOpen={() => setOpen(row.key)}
                    onMapCosts={() => setCosts(true)}
                  />
                ))}
              </ul>
            </section>
          );
        })
      )}
      {current && grid ? (
        <Drawer
          open
          onOpenChange={(next) => !next && setOpen(null)}
          title={current.name}
          closeLabel={fm(km.close)}
          size="lg"
        >
          <KpiDetails
            org={org}
            row={current}
            grid={grid}
            params={params}
            fm={fm}
            locale={locale}
            onChanged={() => setRefresh((n) => n + 1)}
          />
        </Drawer>
      ) : null}
      <Dialog
        open={costs}
        onOpenChange={setCosts}
        title={fm(km.costAccounts)}
        closeLabel={fm(km.close)}
        size="lg"
      >
        <CostAccountsCard org={org} onSaved={() => setRefresh((n) => n + 1)} />
      </Dialog>
    </div>
  );
}
