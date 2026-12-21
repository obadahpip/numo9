"use client";

/**
 * Movement list (H-04-T16, wireframe H-04.3), `/o/:org/inventory/movements`: every stock
 * movement, read-only, newest first — search (item, SKU, document or journal number), type chips
 * with counts (reversals included), location and date filters — with drill links both ways:
 * each row opens its **source document** and its **journal**; `?source_type=&source_id=` shows
 * one document's movements (the editors' "View movements") and `?journal=` the movements a journal
 * posted (the journal viewer's "Stock movements" link, `StockMovementsLink`). The item opens its
 * stock card at that location.
 */
import { Button, Input } from "@numo9/ui";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { documentsApi, stockApi, type LocationRow, type MovementRow } from "./api";
import { mm } from "./movementMessages";

const PAGE = 100;
const TYPES = ["receipt", "issue", "adjustment", "transfer_out", "transfer_in"] as const;
/** Journal sources whose journals may carry stock movements. */
export const STOCK_SOURCES = new Set([
  "purchases.goods_receipt",
  "purchases.bill",
  "sales.invoice_revision",
  "sales.credit_note",
  "inventory.adjustment",
  "inventory.transfer",
]);

export function MovementList({ org }: Readonly<{ org: string }>) {
  const fm = useFormatMessage();
  const search = useSearchParams();
  const sourceType = search.get("source_type") ?? "";
  const sourceId = search.get("source_id") ?? "";
  const journal = search.get("journal") ?? "";
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [rows, setRows] = useState<MovementRow[]>([]);
  const [count, setCount] = useState(0);
  const [counts, setCounts] = useState<Record<string, number>>({});
  const [next, setNext] = useState<number | null>(null);
  const [type, setType] = useState("");
  const [location, setLocation] = useState("");
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [query, setQuery] = useState("");

  useEffect(() => {
    void stockApi.locations(org).then((r) => {
      if (r.status === 200) setLocations(r.body.results);
    });
  }, [org]);

  const load = useCallback(
    (offset = 0) => {
      void documentsApi
        .movements(org, {
          type,
          location,
          from,
          to,
          q: query.trim(),
          sourceType,
          sourceId,
          journal,
          limit: PAGE,
          offset,
        })
        .then((r) => {
          if (r.status !== 200) return;
          setRows((previous) => (offset ? [...previous, ...r.body.results] : r.body.results));
          setCount(r.body.count);
          setCounts(r.body.counts);
          setNext(r.body.next_offset);
        });
    },
    [org, type, location, from, to, query, sourceType, sourceId, journal],
  );
  useEffect(() => load(0), [load]);

  const total = TYPES.reduce((sum, t) => sum + (counts[t] ?? 0), 0);
  const typeLabel = (value: string) =>
    rows.find((r) => r.type === value)?.type_label ?? value.replace("_", " ");
  const chip = (on: boolean) =>
    `rounded-full border px-3 py-1 text-sm ${on ? "border-border-strong bg-surface-muted font-semibold text-fg" : "border-border text-fg"}`;
  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const cell = "px-3 py-2";

  return (
    <div className="flex flex-col gap-4" data-movement-list="">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight text-fg">{fm(mm.title)}</h1>
        <p className="max-w-3xl text-sm text-fg-muted">{fm(mm.intro)}</p>
      </div>
      {sourceId || journal ? (
        <p className="flex flex-wrap gap-3 rounded-md bg-surface-muted p-3 text-sm text-fg">
          <span>{fm(sourceId ? mm.filteredBySource : mm.filteredByJournal)}</span>
          <Link href={`/o/${org}/inventory/movements`} className="text-fg-link underline">
            {fm(mm.clearFilter)}
          </Link>
        </p>
      ) : null}
      <div className="flex flex-wrap items-end gap-3">
        <Input
          type="search"
          aria-label={fm(mm.search)}
          placeholder={fm(mm.search)}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          className="max-w-72"
        />
        <label className={field}>
          {fm(mm.location)}
          <select
            className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
            value={location}
            onChange={(e) => setLocation(e.target.value)}
          >
            <option value="">{fm(mm.allLocations)}</option>
            {locations.map((loc) => (
              <option key={loc.id} value={loc.id}>
                {loc.path}
              </option>
            ))}
          </select>
        </label>
        <label className={field}>
          {fm(mm.from)}
          <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label className={field}>
          {fm(mm.to)}
          <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
      </div>
      <div role="group" aria-label={fm(mm.types)} className="flex flex-wrap gap-2">
        <button
          type="button"
          aria-pressed={type === ""}
          className={chip(type === "")}
          onClick={() => setType("")}
        >
          {fm(mm.all, { count: total })}
        </button>
        {TYPES.map((value) => (
          <button
            key={value}
            type="button"
            aria-pressed={type === value}
            className={chip(type === value)}
            onClick={() => setType(value)}
          >
            {fm(mm.chip, { type: typeLabel(value), count: counts[value] ?? 0 })}
          </button>
        ))}
        <button
          type="button"
          aria-pressed={type === "reversal"}
          className={chip(type === "reversal")}
          onClick={() => setType("reversal")}
        >
          {fm(mm.chip, { type: fm(mm.reversals), count: counts.reversal ?? 0 })}
        </button>
      </div>
      {rows.length === 0 ? (
        <p className="text-sm text-fg-muted">{fm(mm.none)}</p>
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-fg" aria-label={fm(mm.title)}>
            <thead className="bg-surface-muted">
              <tr>
                <th className={`${cell} text-start`}>{fm(mm.date)}</th>
                <th className={`${cell} text-start`}>{fm(mm.type)}</th>
                <th className={`${cell} text-start`}>{fm(mm.item)}</th>
                <th className={`${cell} text-start`}>{fm(mm.location)}</th>
                <th className={`${cell} text-end`}>{fm(mm.qty)}</th>
                <th className={`${cell} text-end`}>{fm(mm.unitCost)}</th>
                <th className={`${cell} text-end`}>{fm(mm.value)}</th>
                <th className={`${cell} text-start`}>{fm(mm.source)}</th>
                <th className={`${cell} text-start`}>{fm(mm.journal)}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id} className="border-t border-border" data-movement={row.id}>
                  <td className={cell}>{row.date}</td>
                  <td className={cell}>
                    {row.reversal_of ? fm(mm.reversal, { type: row.type_label }) : row.type_label}
                  </td>
                  <td className={cell}>
                    <Link
                      href={`/o/${org}/inventory/items/${row.item.id}/stock?location=${row.location.id}`}
                      className="text-fg-link underline"
                    >
                      {row.item.code} {row.item.name}
                    </Link>
                  </td>
                  <td className={cell}>{row.location.name}</td>
                  <td className={`${cell} text-end`}>{row.qty}</td>
                  <td className={`${cell} text-end`}>{row.unit_cost}</td>
                  <td className={`${cell} text-end`}>{row.total_cost}</td>
                  <td className={cell}>
                    {row.source?.url ? (
                      <Link href={row.source.url} className="text-fg-link underline">
                        {row.source.label}
                      </Link>
                    ) : (
                      (row.source?.label ?? "")
                    )}
                  </td>
                  <td className={cell}>
                    {row.journal?.url ? (
                      <Link href={row.journal.url} className="text-fg-link underline">
                        {row.journal.number}
                      </Link>
                    ) : (
                      <span className="text-fg-muted">{fm(mm.noJournal)}</span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <div className="flex items-center gap-3">
        <p className="text-sm text-fg-muted">{fm(mm.shown, { shown: rows.length, count })}</p>
        {next !== null ? <Button onClick={() => load(next)}>{fm(mm.more)}</Button> : null}
      </div>
    </div>
  );
}

/** The journal viewer's drill to the movements a journal posted (H-04-T16): a dt/dd pair. */
export function StockMovementsLink({
  org,
  journal,
  source,
}: Readonly<{ org: string; journal: string; source: { type: string } | null }>) {
  const fm = useFormatMessage();
  if (!source || !STOCK_SOURCES.has(source.type)) return null;
  return (
    <>
      <dt className="text-fg-muted">{fm(mm.journalLink)}</dt>
      <dd>
        <Link
          href={`/o/${org}/inventory/movements?journal=${journal}`}
          className="text-fg-link underline"
        >
          {fm(mm.journalLinkValue)}
        </Link>
      </dd>
    </>
  );
}
