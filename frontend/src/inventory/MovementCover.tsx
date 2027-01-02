"use client";

/**
 * Movement & cover (H-10-T08, wireframes H-10.1 … H-10.3), `/o/:org/inventory/analytics/movement`:
 * one row per tracked item × location — on hand, velocity per day, σ, days of cover (a
 * traffic-light chip that always carries words or a number), last sale and receipt,
 * sell-through, turnover, DIO and the class Fast / Normal / Slow / Dead. The window (30 / 90 /
 * 180 / 365 days, the organisation's default first) and "Exclude stock-out days"; location and
 * search filters; class filter chips with counts and "only insufficient history"; sortable
 * headers (`aria-sort`) with an ⓘ explainer per metric (a dialog: a popover on desktop, a sheet on
 * phones); badges for new pairs, excluded stock-out days and back-orders; row menu and bulk bar —
 * Create write-down draft (one draft adjustment per location, never posted here) and Create
 * markdown scenario (a draft price scenario since H-12, opened from the notice; disabled with its
 * reason while price scenarios are unavailable); CSV / XLSX export of
 * every matching row; cards instead of the table below 768 px.
 */
import {
  Badge,
  Button,
  Checkbox,
  Dialog,
  EmptyState,
  ErrorState,
  formatDate,
  formatMoney,
  formatNumber,
  Input,
  RadioGroup,
  Select,
  type AppLocale,
  type BadgeTone,
} from "@numo9/ui";
import { useLocale } from "next-intl";
import Link from "next/link";
import { useCallback, useEffect, useId, useMemo, useState } from "react";

import { useFormatMessage, type MessageDescriptor } from "@/i18n";

import { stockApi, type LocationRow } from "./api";
import {
  CLASSES,
  coverOf,
  movementApi,
  WINDOWS,
  type Movement,
  type MovementClass,
  type MovementParams,
  type MovementRow,
  type MovementSort,
  type Refusal,
  type Thresholds,
  type Window,
  type WriteDowns,
} from "./movementCoverApi";
import { mc } from "./movementCoverMessages";

type Fm = ReturnType<typeof useFormatMessage>;

const PAGE = 50;
const ALL = "all";
export const CLASS_LABELS: Record<MovementClass, MessageDescriptor> = {
  fast: mc.fast,
  normal: mc.normal,
  slow: mc.slow,
  dead: mc.dead,
};
const CLASS_TONES: Record<MovementClass, BadgeTone> = {
  fast: "info",
  normal: "neutral",
  slow: "warning",
  dead: "danger",
};

export type Metric =
  "velocity" | "sigma" | "cover" | "sellThrough" | "turnover" | "dio" | "stockouts" | "window";
const EXPLAINERS: Record<Metric, [MessageDescriptor, MessageDescriptor]> = {
  velocity: [mc.exVelocityTitle, mc.exVelocity],
  sigma: [mc.exSigmaTitle, mc.exSigma],
  cover: [mc.exCoverTitle, mc.exCover],
  sellThrough: [mc.exSellThroughTitle, mc.exSellThrough],
  turnover: [mc.exTurnoverTitle, mc.exTurnover],
  dio: [mc.exDioTitle, mc.exDio],
  stockouts: [mc.exStockoutsTitle, mc.exStockouts],
  window: [mc.exWindowTitle, mc.exWindow],
};

export const rowKey = (row: MovementRow) => `${row.item.id}:${row.location.id}`;

export interface Filters {
  window?: Window;
  exclude_stockouts?: boolean;
  location: string;
  q: string;
  cls: MovementClass | "";
  insufficient: boolean;
  sort: MovementSort;
  direction: "asc" | "desc";
  offset: number;
}

export const DEFAULT_FILTERS: Filters = {
  location: "",
  q: "",
  cls: "",
  insufficient: false,
  sort: "cover",
  direction: "desc",
  offset: 0,
};

export function paramsOf(filters: Filters): MovementParams {
  return {
    window: filters.window,
    exclude_stockouts: filters.exclude_stockouts,
    location: filters.location || undefined,
    q: filters.q || undefined,
    class: filters.cls || undefined,
    insufficient: filters.insufficient || undefined,
    sort: filters.sort,
    direction: filters.direction,
    limit: PAGE,
    offset: filters.offset,
  };
}

/** Why a row has its class, in words (the "Why this class?" text). */
export function reasonText(row: MovementRow, thresholds: Thresholds, fm: Fm): string {
  switch (row.reason) {
    case "dead.idle":
      return fm(mc.reasonDead, { days: row.idle_days ?? 0, limit: thresholds.dead_days });
    case "slow.no_sales":
      return fm(mc.reasonSlowNoSales);
    case "slow.cover":
      return fm(mc.reasonSlowCover, { limit: thresholds.slow_cover_days });
    case "fast.cover":
      return fm(mc.reasonFast, { limit: thresholds.fast_cover_days });
    default:
      return fm(mc.reasonNormal);
  }
}

export function CoverChip({
  row,
  thresholds,
}: Readonly<{ row: MovementRow; thresholds: Thresholds }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const { kind, tone } = coverOf(row, thresholds);
  const qty = formatNumber(row.on_hand, { locale });
  const days = row.cover_days === null ? "" : formatNumber(row.cover_days, { locale });
  const text =
    kind === "backorder"
      ? fm(mc.backOrder, { qty })
      : kind === "out"
        ? fm(mc.outOfStock)
        : kind === "none"
          ? fm(mc.noRecentSales)
          : fm(mc.coverDays, { days });
  return (
    <Badge
      tone={tone}
      data-cover={tone}
      aria-label={kind === "days" ? fm(mc.coverDaysLabel, { days }) : undefined}
    >
      {text}
    </Badge>
  );
}

export function ClassChip({ cls }: Readonly<{ cls: MovementClass }>) {
  const fm = useFormatMessage();
  const label = fm(CLASS_LABELS[cls]);
  return (
    <Badge tone={CLASS_TONES[cls]} data-class={cls} aria-label={fm(mc.classChip, { label })}>
      {label}
    </Badge>
  );
}

function Badges({ row, excluding }: Readonly<{ row: MovementRow; excluding: boolean }>) {
  const fm = useFormatMessage();
  const shown = [
    row.insufficient_history ? fm(mc.newBadge, { days: row.history_days }) : null,
    excluding && row.stockout_days > 0 ? fm(mc.stockoutBadge, { days: row.stockout_days }) : null,
    row.back_order ? fm(mc.backOrderBadge) : null,
  ].filter((x): x is string => x !== null);
  if (!shown.length) return null;
  return (
    <span className="mt-1 flex flex-wrap gap-1">
      {shown.map((text) => (
        <Badge key={text} tone="neutral" data-badge="">
          {text}
        </Badge>
      ))}
    </span>
  );
}

function ExplainButton({
  metric,
  label,
  onExplain,
}: Readonly<{ metric: Metric; label: string; onExplain: (metric: Metric) => void }>) {
  const fm = useFormatMessage();
  return (
    <button
      type="button"
      className="ms-1 rounded-full px-1 text-fg-muted hover:text-fg focus-visible:outline focus-visible:outline-2"
      aria-label={fm(mc.explain, { metric: label })}
      onClick={() => onExplain(metric)}
      data-explain={metric}
    >
      <span aria-hidden="true">{fm(mc.glyphInfo)}</span>
    </button>
  );
}

function RowMenu({
  row,
  org,
  markdownAvailable,
  onWriteDown,
  onMarkdown,
  onWhy,
}: Readonly<{
  row: MovementRow;
  org: string;
  markdownAvailable: boolean;
  onWriteDown: () => void;
  onMarkdown: () => void;
  onWhy: () => void;
}>) {
  const fm = useFormatMessage();
  const [open, setOpen] = useState(false);
  const id = useId();
  const pair = `${row.item.code} ${row.item.name}`;
  const item = `/o/${org}/inventory/items/${row.item.id}`;
  const act = (action: () => void) => () => {
    setOpen(false);
    action();
  };
  return (
    <div
      className="relative inline-block"
      onKeyDown={(e) => {
        if (e.key === "Escape") setOpen(false);
      }}
    >
      <button
        type="button"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={open ? id : undefined}
        aria-label={fm(mc.rowMenu, { item: pair, location: row.location.code })}
        className="rounded px-2 font-bold hover:bg-surface-muted"
        onClick={() => setOpen((x) => !x)}
      >
        <span aria-hidden="true">{fm(mc.glyphMenu)}</span>
      </button>
      {open ? (
        <ul
          id={id}
          role="menu"
          className="absolute end-0 z-20 mt-1 w-64 rounded-md border border-border bg-surface p-1 text-start shadow-elevation-2"
        >
          <li role="none">
            <Link
              role="menuitem"
              href={item}
              className="block rounded px-3 py-1.5 hover:bg-surface-muted"
            >
              {fm(mc.openItem)}
            </Link>
          </li>
          <li role="none">
            <Link
              role="menuitem"
              href={`${item}/stock`}
              className="block rounded px-3 py-1.5 hover:bg-surface-muted"
            >
              {fm(mc.stockCard)}
            </Link>
          </li>
          <li role="none">
            <button
              type="button"
              role="menuitem"
              className="block w-full rounded px-3 py-1.5 text-start hover:bg-surface-muted"
              onClick={act(onWriteDown)}
            >
              {fm(mc.writeDown)}
            </button>
          </li>
          <li role="none">
            <button
              type="button"
              role="menuitem"
              aria-disabled={!markdownAvailable}
              aria-describedby={markdownAvailable ? undefined : `${id}-md`}
              className="block w-full rounded px-3 py-1.5 text-start hover:bg-surface-muted aria-disabled:text-fg-muted"
              onClick={markdownAvailable ? act(onMarkdown) : undefined}
            >
              {fm(mc.markdown)}
            </button>
            {markdownAvailable ? null : (
              <p id={`${id}-md`} className="px-3 pb-1 text-xs text-fg-muted">
                {fm(mc.markdownUnavailable)}
              </p>
            )}
          </li>
          <li role="none">
            <button
              type="button"
              role="menuitem"
              className="block w-full rounded px-3 py-1.5 text-start hover:bg-surface-muted"
              onClick={act(onWhy)}
            >
              {fm(mc.whyClass)}
            </button>
          </li>
        </ul>
      ) : null}
    </div>
  );
}

function WriteDownDialog({
  org,
  rows,
  open,
  onClose,
  onDone,
}: Readonly<{
  org: string;
  rows: MovementRow[];
  open: boolean;
  onClose: () => void;
  onDone: (result: WriteDowns) => void;
}>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const ids = useId();
  const today = new Date().toISOString().slice(0, 10);
  const [date, setDate] = useState(today);
  const [reference, setReference] = useState("");
  const [mode, setMode] = useState<"whole" | "typed">("whole");
  const [qty, setQty] = useState<Record<string, string>>({});
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const stocked = rows.filter((r) => Number(r.on_hand) > 0);
  useEffect(() => {
    if (!open) return;
    setDate(today);
    setReference(fm(mc.referenceDefault, { date: today }));
    setMode("whole");
    setQty({});
    setError("");
  }, [open, today, fm]);
  const groups = useMemo(() => {
    const out = new Map<string, MovementRow[]>();
    for (const row of stocked)
      out.set(row.location.code, [...(out.get(row.location.code) ?? []), row]);
    return [...out.entries()].sort(([a], [b]) => a.localeCompare(b));
  }, [stocked]);
  const unit = (row: MovementRow) => Number(row.on_hand_value) / Number(row.on_hand);
  const amount = (row: MovementRow) =>
    mode === "whole" ? Number(row.on_hand_value) : unit(row) * Number(qty[rowKey(row)] ?? 0);
  const total = stocked.reduce(
    (sum, row) => sum + (Number.isFinite(amount(row)) ? amount(row) : 0),
    0,
  );
  const create = async () => {
    setBusy(true);
    setError("");
    const result = await movementApi.writeDowns(org, {
      items: stocked.map((row) => ({
        item: row.item.id,
        location: row.location.id,
        ...(mode === "typed" ? { qty: qty[rowKey(row)] ?? "0" } : {}),
      })),
      date,
      reference,
    });
    setBusy(false);
    if (result.status === 201) onDone(result.body as WriteDowns);
    else setError((result.body as Refusal | null)?.detail || fm(mc.failed));
  };
  return (
    <Dialog
      open={open}
      onOpenChange={(next) => (next ? null : onClose())}
      title={fm(mc.dialogTitle)}
      description={fm(mc.dialogLead)}
      closeLabel={fm(mc.close)}
      size="md"
      footer={
        <>
          <Button variant="secondary" onClick={onClose}>
            {fm(mc.cancel)}
          </Button>
          <Button
            variant="primary"
            onClick={() => void create()}
            loading={busy}
            disabled={!stocked.length}
          >
            {fm(mc.createDrafts)}
          </Button>
        </>
      }
    >
      {stocked.length === 0 ? (
        <p className="text-sm">{fm(mc.nothingToWriteDown)}</p>
      ) : (
        <div className="flex flex-col gap-3 text-sm" data-write-down="">
          <div className="flex flex-wrap gap-3">
            <label className="flex flex-col gap-1 font-semibold" htmlFor={`${ids}-date`}>
              {fm(mc.date)}
              <Input
                id={`${ids}-date`}
                type="date"
                value={date}
                onChange={(e) => setDate(e.target.value)}
              />
            </label>
            <label className="flex grow flex-col gap-1 font-semibold" htmlFor={`${ids}-ref`}>
              {fm(mc.reference)}
              <Input
                id={`${ids}-ref`}
                value={reference}
                maxLength={100}
                onChange={(e) => setReference(e.target.value)}
              />
            </label>
          </div>
          <div className="flex flex-col gap-1">
            <span id={`${ids}-mode`} className="font-semibold">
              {fm(mc.quantityChoice)}
            </span>
            <RadioGroup
              aria-labelledby={`${ids}-mode`}
              value={mode}
              onValueChange={(value) => setMode(value as "whole" | "typed")}
              options={[
                { value: "whole", label: fm(mc.wholeOnHand) },
                { value: "typed", label: fm(mc.typed) },
              ]}
            />
          </div>
          {groups.map(([code, lines], index) => (
            <section key={code} aria-label={fm(mc.draftFor, { location: code, n: index + 1 })}>
              <h3 className="font-semibold">{fm(mc.draftFor, { location: code, n: index + 1 })}</h3>
              <ul className="mt-1 flex flex-col gap-1">
                {lines.map((row) => (
                  <li key={rowKey(row)} className="flex items-center justify-between gap-3">
                    <span>
                      {row.item.code} {row.item.name}
                    </span>
                    <span className="flex items-center gap-3 tabular-nums">
                      {mode === "typed" ? (
                        <Input
                          className="w-24"
                          inputMode="decimal"
                          aria-label={fm(mc.qtyFor, { item: `${row.item.code} ${row.item.name}` })}
                          value={qty[rowKey(row)] ?? ""}
                          onChange={(e) =>
                            setQty((all) => ({ ...all, [rowKey(row)]: e.target.value }))
                          }
                        />
                      ) : (
                        <span>
                          {fm(mc.writeOff, { qty: formatNumber(row.on_hand, { locale }) })}
                        </span>
                      )}
                      <span className="w-24 text-end">
                        {formatMoney((Number.isFinite(amount(row)) ? amount(row) : 0).toFixed(2), {
                          locale,
                        })}
                      </span>
                    </span>
                  </li>
                ))}
              </ul>
            </section>
          ))}
          <p className="flex justify-between border-t border-border pt-2 font-semibold">
            <span>{fm(mc.estimated)}</span>
            <span className="tabular-nums" data-testid="write-down-total">
              {formatMoney(total.toFixed(2), { locale })}
            </span>
          </p>
          <p className="text-xs text-fg-muted">{fm(mc.estimatedNote)}</p>
          {error ? (
            <p role="alert" className="text-fg-danger">
              {error}
            </p>
          ) : null}
        </div>
      )}
    </Dialog>
  );
}

function SortHeader({
  label,
  sort,
  filters,
  onSort,
  align = "end",
  metric,
  onExplain,
}: Readonly<{
  label: string;
  sort: MovementSort;
  filters: Filters;
  onSort: (sort: MovementSort) => void;
  align?: "start" | "end";
  metric?: Metric;
  onExplain: (metric: Metric) => void;
}>) {
  const fm = useFormatMessage();
  const active = filters.sort === sort;
  return (
    <th
      scope="col"
      aria-sort={active ? (filters.direction === "asc" ? "ascending" : "descending") : undefined}
      className={align === "end" ? "py-1 text-end font-medium" : "py-1 text-start font-medium"}
    >
      <span className="inline-flex items-center">
        <button
          type="button"
          className="font-medium hover:underline"
          aria-label={fm(mc.sortBy, { column: label })}
          onClick={() => onSort(sort)}
        >
          {label}
          {active ? (
            <span aria-hidden="true" className="ms-1">
              {fm(filters.direction === "asc" ? mc.sortAsc : mc.sortDesc)}
            </span>
          ) : null}
        </button>
        {metric ? <ExplainButton metric={metric} label={label} onExplain={onExplain} /> : null}
      </span>
    </th>
  );
}

export function MovementCover({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const locale = useLocale() as AppLocale;
  const [filters, setFilters] = useState<Filters>(DEFAULT_FILTERS);
  const [body, setBody] = useState<Movement | null>(null);
  const [failed, setFailed] = useState(false);
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [selected, setSelected] = useState<Record<string, MovementRow>>({});
  const [explain, setExplain] = useState<Metric | null>(null);
  const [why, setWhy] = useState<MovementRow | null>(null);
  const [writing, setWriting] = useState<MovementRow[] | null>(null);
  const [drafts, setDrafts] = useState<WriteDowns | null>(null);
  const [notice, setNotice] = useState("");

  const params = useMemo(() => paramsOf(filters), [filters]);
  const load = useCallback(async () => {
    setFailed(false);
    const result = await movementApi.movement(org, params);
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
    void stockApi.locations(org).then((r) => r.status === 200 && setLocations(r.body.results));
  }, [org]);

  const set = (patch: Partial<Filters>) => setFilters((all) => ({ ...all, offset: 0, ...patch }));
  const sortBy = (sort: MovementSort) =>
    setFilters((all) => ({
      ...all,
      offset: 0,
      sort,
      direction: all.sort === sort && all.direction === "desc" ? "asc" : "desc",
    }));
  const windowDays = filters.window ?? body?.window ?? 90;
  const excluding = filters.exclude_stockouts ?? body?.exclude_stockouts ?? false;
  const thresholds = body?.thresholds ?? {
    dead_days: 180,
    slow_cover_days: 180,
    fast_cover_days: 30,
  };
  const date = (value: string | null) => (value ? formatDate(value, { locale }) : fm(mc.never));
  const opt = (
    value: string | null,
    render: (v: string) => string = (v) => formatNumber(v, { locale }),
  ) => (value === null ? fm(mc.notDefined) : render(value));
  const pct = (v: string) => fm(mc.percent, { value: formatNumber(v, { locale }) });
  const rows = body?.rows ?? [];
  const chosen = Object.values(selected);
  const allOnPage = rows.length > 0 && rows.every((r) => selected[rowKey(r)]);
  const toggle = (row: MovementRow, on: boolean) =>
    setSelected((all) => {
      const next = { ...all };
      if (on) next[rowKey(row)] = row;
      else delete next[rowKey(row)];
      return next;
    });
  const markdown = async (items: MovementRow[]) => {
    const result = await movementApi.markdown(
      org,
      items.map((r) => ({ item: r.item.id, location: r.location.id })),
    );
    if (result.status === 201) {
      const made = result.body as { href: string };
      setNotice(made.href);
    } else setNotice((result.body as Refusal | null)?.detail || fm(mc.failed));
  };
  const columnLabel = (descriptor: MessageDescriptor) => fm(descriptor);
  const pair = (row: MovementRow) => `${row.item.code} ${row.item.name}`;

  return (
    <main className="flex flex-col gap-4" data-movement-cover="">
      <header className="flex flex-wrap items-start justify-between gap-4">
        <div>
          <h1 className="page-title">{fm(mc.title)}</h1>
          <p className="max-w-3xl text-sm text-fg-muted">{fm(mc.lead)}</p>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm text-fg-muted" data-testid="snapshot">
            {body?.snapshot.last_date
              ? fm(mc.snapshot, { date: formatDate(body.snapshot.last_date, { locale }) })
              : fm(mc.noSnapshot)}
          </p>
          <Button asChild variant="secondary" size="sm">
            <a href={movementApi.exportUrl(org, params, "csv")} download>
              {fm(mc.exportCsv)}
            </a>
          </Button>
          <Button asChild variant="secondary" size="sm">
            <a href={movementApi.exportUrl(org, params, "xlsx")} download>
              {fm(mc.exportXlsx)}
            </a>
          </Button>
        </div>
      </header>

      <section className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface-muted p-3">
        <span className="inline-flex items-center">
          <div
            role="group"
            aria-label={fm(mc.windowLabel)}
            className="inline-flex rounded-md border border-border"
          >
            {WINDOWS.map((days) => (
              <button
                key={days}
                type="button"
                aria-pressed={days === windowDays}

                onClick={() => set({ window: days })}
                className={
                  days === windowDays
                    ? "bg-tone-note px-3 py-1.5 text-sm font-semibold text-tone-ink first:rounded-s-md last:rounded-e-md"
                    : "px-3 py-1.5 text-sm hover:bg-surface-muted first:rounded-s-md last:rounded-e-md"
                }
              >
                <span aria-hidden="true">{fm(mc.windowDays, { days })}</span>
                <span className="sr-only">{fm(mc.windowDaysLong, { days })}</span>
              </button>
            ))}
          </div>
          <ExplainButton metric="window" label={fm(mc.windowLabel)} onExplain={setExplain} />
        </span>
        <span className="inline-flex items-center">
          <Checkbox
            checked={excluding}
            onCheckedChange={(value) => set({ exclude_stockouts: value === true })}
            label={fm(mc.excludeStockouts)}
          />
          <ExplainButton
            metric="stockouts"
            label={fm(mc.excludeStockouts)}
            onExplain={setExplain}
          />
        </span>
        {locations.length ? (
          <Select
            aria-label={fm(mc.location)}
            value={filters.location || ALL}
            onValueChange={(value) => set({ location: value === ALL ? "" : value })}
            options={[
              { value: ALL, label: fm(mc.allLocations) },
              ...locations.map((l) => ({ value: l.id, label: `${l.code} · ${l.name}` })),
            ]}
          />
        ) : null}
        <Input
          type="search"
          aria-label={fm(mc.search)}
          placeholder={fm(mc.search)}
          value={filters.q}
          onChange={(e) => set({ q: e.target.value })}
          className="max-w-64"
        />
      </section>

      {body ? (
        <section className="flex flex-wrap items-center gap-2">
          <div role="group" aria-label={fm(mc.classFilter)} className="flex flex-wrap gap-2">
            <button
              type="button"
              aria-pressed={filters.cls === ""}
              onClick={() => set({ cls: "" })}
              className="rounded-full border border-border px-3 py-0.5 text-sm font-semibold aria-pressed:border-tone-line aria-pressed:bg-tone-note aria-pressed:text-tone-ink"
            >
              {fm(mc.classAll, { count: body.counts.all })}
            </button>
            {CLASSES.map((cls) => (
              <button
                key={cls}
                type="button"
                aria-pressed={filters.cls === cls}
                data-filter={cls}
                onClick={() => set({ cls })}
                className="rounded-full border border-border px-3 py-0.5 text-sm font-semibold aria-pressed:border-tone-line aria-pressed:bg-tone-note aria-pressed:text-tone-ink"
              >
                {fm(mc.classCount, { label: fm(CLASS_LABELS[cls]), count: body.counts[cls] })}
              </button>
            ))}
          </div>
          <Checkbox
            checked={filters.insufficient}
            onCheckedChange={(value) => set({ insufficient: value === true })}
            label={fm(mc.onlyInsufficient, { count: body.counts.insufficient_history })}
          />
        </section>
      ) : null}

      {chosen.length ? (
        <section
          aria-label={fm(mc.bulkLabel)}
          className="sticky top-[calc(var(--n9-size-top-nav)+0.5rem)] z-10 flex flex-wrap items-center gap-3 rounded-lg bg-tone-note p-3 text-tone-ink"
          data-bulk-bar=""
        >
          <span className="font-semibold">{fm(mc.selected, { count: chosen.length })}</span>
          <Button variant="secondary" size="sm" onClick={() => setWriting(chosen)}>
            {fm(mc.writeDown)}
          </Button>
          <Button
            variant="secondary"
            size="sm"
            disabled={!body?.markdown_available}
            aria-describedby={body?.markdown_available ? undefined : "markdown-why"}
            onClick={() => void markdown(chosen)}
          >
            {fm(mc.markdown)}
          </Button>
          <Button
            variant="ghost"
            size="sm"
            className="text-tone-ink"
            onClick={() => setSelected({})}
          >
            {fm(mc.clearSelection)}
          </Button>
          {body?.markdown_available ? null : (
            <p id="markdown-why" className="w-full text-xs">
              {fm(mc.markdownUnavailable)}
            </p>
          )}
        </section>
      ) : null}

      {drafts ? (
        <div
          role="status"
          className="rounded-lg border border-border bg-surface-success-subtle p-3 text-sm"
        >
          <p className="font-semibold text-fg-success">
            {fm(mc.draftsCreated, { count: drafts.drafts.length })}
          </p>
          <p className="flex flex-wrap gap-3">
            {drafts.drafts.map((d) => (
              <Link key={d.id} href={d.href} className="text-fg-accent underline">
                {fm(mc.openDraft, { location: d.location.code })}
              </Link>
            ))}
          </p>
        </div>
      ) : null}
      {notice ? (
        <p role="status" className="text-sm">
          {notice.startsWith("/o/") ? (
            // H-12-T09: the markdown action made a draft price scenario — open its editor.
            <Link href={notice} className="text-link" data-markdown-scenario="">
              {fm(mc.openMarkdown)}
            </Link>
          ) : (
            notice
          )}
        </p>
      ) : null}

      {failed ? (
        <ErrorState
          title={fm(mc.loadError)}
          retryLabel={fm(mc.retry)}
          onRetry={() => void load()}
        />
      ) : body === null ? null : body.counts.all === 0 && !filters.q ? (
        <EmptyState title={fm(mc.emptyTitle)} body={fm(mc.emptyBody)} />
      ) : rows.length === 0 && filters.cls ? (
        <EmptyState
          title={fm(mc.emptyClassTitle, { label: fm(CLASS_LABELS[filters.cls]).toLowerCase() })}
          body={fm(mc.emptyClassBody)}
          actions={[
            <Button key="all" variant="secondary" onClick={() => set({ cls: "" })}>
              {fm(mc.showAll)}
            </Button>,
          ]}
        />
      ) : (
        <>
          <div className="hidden overflow-x-auto rounded-lg border border-border md:block">
            <table className="w-full text-sm" data-testid="movement-table">
              <caption className="sr-only">{fm(mc.title)}</caption>
              <thead>
                <tr className="text-fg-muted">
                  <th scope="col" className="px-2 py-1 text-start font-medium">
                    <Checkbox
                      aria-label={fm(mc.selectAll)}
                      checked={allOnPage}
                      onCheckedChange={(value) => rows.forEach((r) => toggle(r, value === true))}
                    />
                  </th>
                  <SortHeader
                    label={columnLabel(mc.item)}
                    sort="item"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.locationCol)}
                    sort="location"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.onHand)}
                    sort="on_hand"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.velocity)}
                    sort="velocity"
                    metric="velocity"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.sigma)}
                    sort="sigma"
                    metric="sigma"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.cover)}
                    sort="cover"
                    metric="cover"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.lastSale)}
                    sort="last_sale"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.lastReceipt)}
                    sort="last_receipt"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.sellThrough)}
                    sort="sell_through"
                    metric="sellThrough"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.turnover)}
                    sort="turnover"
                    metric="turnover"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.dio)}
                    sort="dio"
                    metric="dio"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <SortHeader
                    label={columnLabel(mc.classCol)}
                    sort="class"
                    align="start"
                    filters={filters}
                    onSort={sortBy}
                    onExplain={setExplain}
                  />
                  <th scope="col" className="py-1 text-end font-medium">
                    <span className="sr-only">{fm(mc.actions)}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => (
                  <tr
                    key={rowKey(row)}
                    className="border-t border-border align-top"
                    data-row={rowKey(row)}
                  >
                    <td className="px-2 py-1.5">
                      <Checkbox
                        aria-label={fm(mc.selectRow, {
                          item: pair(row),
                          location: row.location.code,
                        })}
                        checked={Boolean(selected[rowKey(row)])}
                        onCheckedChange={(value) => toggle(row, value === true)}
                      />
                    </td>
                    <td className="py-1.5">
                      <Link
                        href={`/o/${org}/inventory/items/${row.item.id}/stock`}
                        className="text-fg-accent underline"
                      >
                        {pair(row)}
                      </Link>
                      <Badges row={row} excluding={excluding} />
                    </td>
                    <td className="py-1.5">{row.location.name}</td>
                    <td
                      className={
                        Number(row.on_hand) < 0
                          ? "py-1.5 text-end tabular-nums text-fg-danger"
                          : "py-1.5 text-end tabular-nums"
                      }
                    >
                      {formatNumber(row.on_hand, { locale })}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">
                      {formatNumber(row.velocity, { locale })}
                    </td>
                    <td className="py-1.5 text-end tabular-nums">
                      {formatNumber(row.sigma, { locale, maximumFractionDigits: 2 })}
                    </td>
                    <td className="py-1.5 ps-3">
                      <CoverChip row={row} thresholds={thresholds} />
                    </td>
                    <td className="py-1.5">{date(row.last_sale)}</td>
                    <td className="py-1.5">{date(row.last_receipt)}</td>
                    <td className="py-1.5 text-end tabular-nums">{opt(row.sell_through, pct)}</td>
                    <td className="py-1.5 text-end tabular-nums">{opt(row.turnover)}</td>
                    <td className="py-1.5 text-end tabular-nums">{opt(row.dio)}</td>
                    <td className="py-1.5 ps-3">
                      <ClassChip cls={row.class} />
                    </td>
                    <td className="py-1.5 text-end">
                      <RowMenu
                        row={row}
                        org={org}
                        markdownAvailable={Boolean(body.markdown_available)}
                        onWriteDown={() => setWriting([row])}
                        onMarkdown={() => void markdown([row])}
                        onWhy={() => setWhy(row)}
                      />
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="flex flex-col gap-3 md:hidden" data-testid="movement-cards">
            {rows.map((row) => (
              <li
                key={rowKey(row)}
                className="rounded-lg border border-border p-3"
                data-card={rowKey(row)}
              >
                <div className="flex items-start justify-between gap-2">
                  <Checkbox
                    aria-label={fm(mc.selectRow, { item: pair(row), location: row.location.code })}
                    checked={Boolean(selected[rowKey(row)])}
                    onCheckedChange={(value) => toggle(row, value === true)}
                    label={pair(row)}
                  />
                  <RowMenu
                    row={row}
                    org={org}
                    markdownAvailable={Boolean(body.markdown_available)}
                    onWriteDown={() => setWriting([row])}
                    onMarkdown={() => void markdown([row])}
                    onWhy={() => setWhy(row)}
                  />
                </div>
                <p className="ms-7 text-sm text-fg-muted">{row.location.name}</p>
                <p className="ms-7 mt-1 flex flex-wrap items-center justify-between gap-2">
                  <CoverChip row={row} thresholds={thresholds} />
                  <ClassChip cls={row.class} />
                </p>
                <p className="ms-7 mt-1 text-xs">
                  {fm(mc.cardLine, {
                    velocity: formatNumber(row.velocity, { locale, maximumFractionDigits: 2 }),
                    onHand: formatNumber(row.on_hand, { locale }),
                    date: date(row.last_sale),
                  })}
                </p>
                <span className="ms-7 block">
                  <Badges row={row} excluding={excluding} />
                </span>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap items-center justify-between gap-3 text-sm">
            <p className="text-fg-muted" data-testid="rows-summary">
              {fm(mc.rowsSummary, {
                from: body.total ? body.offset + 1 : 0,
                to: body.offset + rows.length,
                total: body.total,
              })}
            </p>
            <span className="flex gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={body.offset === 0}
                onClick={() =>
                  setFilters((all) => ({ ...all, offset: Math.max(all.offset - PAGE, 0) }))
                }
              >
                {fm(mc.previous)}
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={body.offset + rows.length >= body.total}
                onClick={() => setFilters((all) => ({ ...all, offset: all.offset + PAGE }))}
              >
                {fm(mc.next)}
              </Button>
            </span>
          </div>
        </>
      )}

      <Dialog
        open={explain !== null}
        onOpenChange={(open) => (open ? null : setExplain(null))}
        title={explain ? fm(EXPLAINERS[explain][0]) : ""}
        closeLabel={fm(mc.close)}
        size="sm"
      >
        {explain ? (
          <div className="flex flex-col gap-3 text-sm" data-explainer={explain}>
            <p>
              {fm(EXPLAINERS[explain][1], {
                fast: thresholds.fast_cover_days,
                slow: thresholds.slow_cover_days,
              })}
            </p>
            <p className="text-xs text-fg-muted">{fm(mc.glossary)}</p>
          </div>
        ) : null}
      </Dialog>
      <Dialog
        open={why !== null}
        onOpenChange={(open) => (open ? null : setWhy(null))}
        title={why ? fm(mc.whyTitle, { item: pair(why), label: fm(CLASS_LABELS[why.class]) }) : ""}
        closeLabel={fm(mc.close)}
        size="sm"
      >
        {why ? <p className="text-sm">{reasonText(why, thresholds, fm)}</p> : null}
      </Dialog>
      <WriteDownDialog
        org={org}
        rows={writing ?? []}
        open={writing !== null}
        onClose={() => setWriting(null)}
        onDone={(result) => {
          setWriting(null);
          setSelected({});
          setDrafts(result);
        }}
      />
    </main>
  );
}
