"use client";

/**
 * On-hand pivot (H-03-T10), `/o/:org/inventory/stock` (wireframe H-03.2): tracked items × the
 * locations, with on hand per location, then total on hand, reserved, available and on order,
 * in each item's base unit. Location switcher (all, or one with what is inside it), "as at" date
 * (the sum of movements up to that date), search, stock chips (in stock / out / back-ordered)
 * and CSV export of what is shown. Rows are **virtualised** — only the rows in view are in the
 * DOM — so 10,000 items × 5 locations render in well under a second. A quantity opens the item's
 * stock card at that location.
 */
import { Badge, Button, Input } from "@numo9/ui";
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { stockApi, type LocationRow, type StockItemRef, type StockLevels } from "./api";
import { sm } from "./stockMessages";

export const ROW_HEIGHT = 44;
const VIEW_HEIGHT = 560;
const OVERSCAN = 6;

type Chip = "all" | "in" | "out" | "back";

export interface PivotRow {
  item: StockItemRef;
  byLocation: Record<string, number>;
  onHand: number;
  reserved: number;
  onOrder: number;
}

/** Rows per item from the API's item × location figures (every tracked item, even without stock). */
export function pivotRows(body: StockLevels): PivotRow[] {
  const rows = new Map<string, PivotRow>();
  for (const item of body.items) {
    rows.set(item.id, { item, byLocation: {}, onHand: 0, reserved: 0, onOrder: 0 });
  }
  for (const level of body.results) {
    const row = rows.get(level.item);
    if (!row) continue;
    const qty = Number(level.qty_on_hand);
    row.byLocation[level.location] = (row.byLocation[level.location] ?? 0) + qty;
    row.onHand += qty;
    row.reserved += Number(level.qty_reserved);
    row.onOrder += Number(level.qty_on_order);
  }
  return [...rows.values()];
}

function fmtQty(value: number): string {
  return Number.isInteger(value) ? String(value) : String(Number(value.toFixed(6)));
}

export function csvOf(rows: readonly PivotRow[], locations: readonly LocationRow[]): string {
  const cell = (value: string) => (/[",\n]/.test(value) ? `"${value.replace(/"/g, '""')}"` : value);
  const head = ["code", "name", "unit", ...locations.map((l) => l.code), "on_hand", "reserved"];
  const lines = [head.map(cell).join(",")];
  for (const row of rows) {
    lines.push(
      [
        row.item.code,
        row.item.name,
        row.item.base_unit ?? "",
        ...locations.map((l) => fmtQty(row.byLocation[l.id] ?? 0)),
        fmtQty(row.onHand),
        fmtQty(row.reserved),
      ]
        .map(cell)
        .join(","),
    );
  }
  return `${lines.join("\n")}\n`;
}

export function OnHandPivot({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [body, setBody] = useState<StockLevels | null>(null);
  const [location, setLocation] = useState("");
  const [inside, setInside] = useState(true);
  const [asAt, setAsAt] = useState("");
  const [query, setQuery] = useState("");
  const [chip, setChip] = useState<Chip>("all");
  const [top, setTop] = useState(0);
  const scroller = useRef<HTMLDivElement>(null);

  // A new filter shows its first rows: back to the top of the list.
  useEffect(() => {
    setTop(0);
    if (scroller.current) scroller.current.scrollTop = 0;
  }, [chip, query, body]);

  useEffect(() => {
    void stockApi.locations(org).then((r) => {
      if (r.status === 200) setLocations(r.body.results);
    });
  }, [org]);

  const load = useCallback(() => {
    void stockApi
      .stockLevels(org, { location: location || undefined, includeInside: inside, asAt })
      .then((r) => {
        if (r.status === 200) setBody(r.body);
      });
  }, [org, location, inside, asAt]);
  useEffect(load, [load]);

  const columns = useMemo(() => body?.locations ?? [], [body]);
  const all = useMemo(() => (body ? pivotRows(body) : []), [body]);
  const text = query.trim().toLowerCase();
  const matching = useMemo(
    () =>
      all.filter(
        (row) =>
          !text ||
          row.item.code.toLowerCase().includes(text) ||
          row.item.name.toLowerCase().includes(text) ||
          (row.item.sku ?? "").toLowerCase() === text,
      ),
    [all, text],
  );
  const counts = {
    all: matching.length,
    in: matching.filter((r) => r.onHand > 0).length,
    out: matching.filter((r) => r.onHand === 0).length,
    back: matching.filter((r) => r.onHand < 0).length,
  };
  const shown = matching.filter(
    (r) =>
      chip === "all" ||
      (chip === "in" && r.onHand > 0) ||
      (chip === "out" && r.onHand === 0) ||
      (chip === "back" && r.onHand < 0),
  );

  const first = Math.max(0, Math.floor(top / ROW_HEIGHT) - OVERSCAN);
  const last = Math.min(shown.length, Math.ceil((top + VIEW_HEIGHT) / ROW_HEIGHT) + OVERSCAN);
  const visible = shown.slice(first, last);
  const template = `minmax(16rem, 2fr) repeat(${columns.length + 4}, minmax(6.5rem, 1fr))`;

  const exportCsv = () => {
    const blob = new Blob([csvOf(shown, columns)], { type: "text/csv;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = `stock-on-hand${asAt ? `-${asAt}` : ""}.csv`;
    link.click();
    URL.revokeObjectURL(url);
  };

  const chipClass = (on: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${on ? "border-border-strong bg-surface-muted font-semibold text-fg" : "border-border text-fg"}`;
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const cardHref = (item: string, where?: string) =>
    `/o/${org}/inventory/items/${item}/stock${where ? `?location=${where}` : ""}`;

  return (
    <div className="flex flex-col gap-4" data-stock-pivot="">
      <div>
        <h1 className="page-title">{fm(sm.pivotTitle)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(sm.pivotIntro)}</p>
      </div>
      <div className="flex flex-wrap items-end gap-3">
        <label className={field}>
          {fm(sm.location)}
          <select
            className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          >
            <option value="">{fm(sm.allLocations)}</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.path}
              </option>
            ))}
          </select>
        </label>
        <label className="flex items-center gap-2 text-sm text-fg">
          <input
            type="checkbox"
            checked={inside}
            onChange={(e) => setInside(e.target.checked)}
            disabled={!location}
          />
          {fm(sm.includeInside)}
        </label>
        <label className={field}>
          {fm(sm.asAt)}
          <Input type="date" value={asAt} onChange={(e) => setAsAt(e.target.value)} />
        </label>
        <Input
          type="search"
          aria-label={fm(sm.search)}
          placeholder={fm(sm.search)}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="max-w-64"
        />
        <Button onClick={exportCsv} disabled={shown.length === 0}>
          {fm(sm.export)}
        </Button>
      </div>
      <div role="group" aria-label={fm(sm.chips)} className="flex flex-wrap gap-2">
        {(
          [
            ["all", sm.chipAll],
            ["in", sm.chipIn],
            ["out", sm.chipOut],
            ["back", sm.chipBack],
          ] as const
        ).map(([value, label]) => (
          <button
            key={value}
            type="button"
            aria-pressed={chip === value}
            className={chipClass(chip === value)}
            onClick={() => setChip(value)}
          >
            {fm(label, { count: counts[value] })}
          </button>
        ))}
      </div>
      {body && shown.length === 0 ? (
        <p className="n9-none" data-size="page">
          {fm(sm.none)}
        </p>
      ) : (
        <div
          role="table"
          aria-label={fm(sm.pivotTitle)}
          aria-rowcount={shown.length + 1}
          tabIndex={0}
          className="overflow-auto rounded-md border border-border"
          style={{ maxHeight: VIEW_HEIGHT + ROW_HEIGHT }}
          ref={scroller}
          onScroll={(e) => setTop(e.currentTarget.scrollTop)}
          data-pivot-scroll=""
        >
          <div role="rowgroup" className="sticky top-0 z-10 bg-surface-muted">
            <div
              role="row"
              aria-rowindex={1}
              className="grid text-sm font-semibold text-fg"
              style={{ gridTemplateColumns: template, height: ROW_HEIGHT }}
            >
              <span role="columnheader" className="px-3 py-3">
                {fm(sm.item)}
              </span>
              {columns.map((loc) => (
                <span key={loc.id} role="columnheader" className="px-3 py-3 text-end">
                  {loc.code}
                </span>
              ))}
              <span role="columnheader" className="px-3 py-3 text-end">
                {fm(sm.total)}
              </span>
              <span role="columnheader" className="px-3 py-3 text-end">
                {fm(sm.reserved)}
              </span>
              <span role="columnheader" className="px-3 py-3 text-end">
                {fm(sm.available)}
              </span>
              <span role="columnheader" className="px-3 py-3 text-end">
                {fm(sm.onOrder)}
              </span>
            </div>
          </div>
          <div role="rowgroup" style={{ height: shown.length * ROW_HEIGHT, position: "relative" }}>
            {visible.map((row, offset) => {
              const index = first + offset;
              return (
                <div
                  key={row.item.id}
                  role="row"
                  aria-rowindex={index + 2}
                  data-pivot-row={row.item.code}
                  className="absolute inset-x-0 grid border-t border-border text-sm text-fg"
                  style={{
                    gridTemplateColumns: template,
                    height: ROW_HEIGHT,
                    top: index * ROW_HEIGHT,
                  }}
                >
                  <span role="cell" className="flex items-center gap-2 truncate px-3">
                    <span className="font-mono" translate="no">
                      {row.item.code}
                    </span>
                    <span className="truncate">{row.item.name}</span>
                    {row.onHand === 0 ? <Badge tone="warning">{fm(sm.out)}</Badge> : null}
                    {row.onHand < 0 ? <Badge tone="danger">{fm(sm.backOrdered)}</Badge> : null}
                  </span>
                  {columns.map((loc) => {
                    const qty = row.byLocation[loc.id];
                    return (
                      <span key={loc.id} role="cell" className="flex items-center justify-end px-3">
                        {qty === undefined ? null : (
                          <Link
                            href={cardHref(row.item.id, loc.id)}
                            className="text-fg-link underline"
                            aria-label={fm(sm.openCard, {
                              qty: fmtQty(qty),
                              item: row.item.code,
                              location: loc.name,
                            })}
                          >
                            {fmtQty(qty)}
                          </Link>
                        )}
                      </span>
                    );
                  })}
                  <span role="cell" className="flex items-center justify-end px-3 font-semibold">
                    {fmtQty(row.onHand)}
                  </span>
                  <span role="cell" className="flex items-center justify-end px-3">
                    {fmtQty(row.reserved)}
                  </span>
                  <span role="cell" className="flex items-center justify-end px-3">
                    {fmtQty(row.onHand - row.reserved)}
                  </span>
                  <span role="cell" className="flex items-center justify-end px-3">
                    {fmtQty(row.onOrder)}
                  </span>
                </div>
              );
            })}
          </div>
        </div>
      )}
      <p className="text-sm text-fg-muted">{fm(sm.rowsShown, { count: shown.length })}</p>
    </div>
  );
}
