"use client";

/**
 * Stock card (H-03-T11, wireframe H-03.3): an item's tiles (on hand, reserved, available, on
 * order; the back-ordering setting), filters (location with what is inside it, date range,
 * movement type) and one row per movement with in / out, the **running quantity** (the API's
 * values: opening + in − out, every movement counted even when a type filter hides some), unit
 * cost and value, and drill links to the source document and the journal. Shown on the item's
 * Stock tab (H-03-T12) at `/o/:org/inventory/items/:id/stock`.
 */
import { Input } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { stockApi, type LocationRow, type MovementType, type StockCard as Card } from "./api";
import { am } from "./assemblyMessages";
import { cm } from "./costingMessages";
import { sm } from "./stockMessages";
import { aim } from "./itemAnalyticsMessages";
import { tm } from "./trackingMessages";
import { WhyThisCost } from "./WhyThisCost";

const TYPES: readonly MovementType[] = [
  "receipt",
  "issue",
  "adjustment",
  "transfer_out",
  "transfer_in",
];

export function StockCard({
  org,
  item,
  initialLocation = "",
}: Readonly<{ org: string; item: string; initialLocation?: string }>) {
  const fm = useFormatMessage();
  const [locations, setLocations] = useState<LocationRow[]>([]);
  const [card, setCard] = useState<Card | null>(null);
  const [location, setLocation] = useState(initialLocation);
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [type, setType] = useState<MovementType | "">("");

  useEffect(() => {
    void stockApi.locations(org).then((r) => {
      if (r.status === 200) setLocations(r.body.results);
    });
  }, [org]);
  useEffect(() => {
    void stockApi
      .stockCard(org, item, { location: location || undefined, from, to, type })
      .then((r) => {
        if (r.status === 200) setCard(r.body);
      });
  }, [org, item, location, from, to, type]);

  const field = "flex flex-col gap-1 text-sm font-semibold text-fg";
  const tiles = card
    ? ([
        [sm.tileOnHand, card.tiles.on_hand],
        [sm.tileReserved, card.tiles.reserved],
        [sm.tileAvailable, card.tiles.available],
        [sm.tileOnOrder, card.tiles.on_order],
      ] as const)
    : [];
  const cell = "px-3 py-2";

  return (
    <section className="flex flex-col gap-4" data-stock-card="" aria-label={fm(sm.cardTitle)}>
      {card ? (
        <>
          <dl className="grid grid-cols-2 gap-3 md:grid-cols-4">
            {tiles.map(([label, value]) => (
              <div key={label.id} className="rounded-md border border-border bg-surface-muted p-3">
                <dt className="text-xs font-semibold text-fg-muted">{fm(label)}</dt>
                <dd className="text-xl font-semibold text-fg" data-tile={label.id}>
                  {value} {card.item.base_unit}
                </dd>
              </div>
            ))}
          </dl>
          <p className="flex flex-wrap gap-2 text-sm text-fg-muted">
            <span>{fm(card.item.allow_backorder ? sm.backorderOn : sm.backorderOff)}</span>
            <span>{fm(sm.baseUnit, { unit: card.item.base_unit ?? "" })}</span>
          </p>
        </>
      ) : null}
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
        <label className={field}>
          {fm(sm.from)}
          <Input type="date" value={from} onChange={(e) => setFrom(e.target.value)} />
        </label>
        <label className={field}>
          {fm(sm.to)}
          <Input type="date" value={to} onChange={(e) => setTo(e.target.value)} />
        </label>
        <label className={field}>
          {fm(sm.type)}
          <select
            className="min-h-10 rounded-md border border-border bg-surface px-2 text-sm text-fg"
            value={type}
            onChange={(e) => setType(e.target.value as MovementType | "")}
          >
            <option value="">{fm(sm.allTypes)}</option>
            {TYPES.map((value) => (
              <option key={value} value={value}>
                {card?.results.find((r) => r.type === value)?.type_label ?? value}
              </option>
            ))}
          </select>
        </label>
      </div>
      {card && card.results.length === 0 && card.opening === "0" ? (
        <p className="text-sm text-fg-muted">{fm(sm.noMovements)}</p>
      ) : card ? (
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-fg">
            <thead className="bg-surface-muted text-start">
              <tr>
                <th className={`${cell} text-start`}>{fm(sm.date)}</th>
                <th className={`${cell} text-start`}>{fm(sm.type)}</th>
                <th className={`${cell} text-start`}>{fm(sm.location)}</th>
                <th className={`${cell} text-end`}>{fm(sm.in)}</th>
                <th className={`${cell} text-end`}>{fm(sm.outQty)}</th>
                <th className={`${cell} text-end`}>{fm(sm.running)}</th>
                <th className={`${cell} text-end`}>{fm(sm.unitCost)}</th>
                <th className={`${cell} text-end`}>{fm(sm.value)}</th>
                <th className={`${cell} text-start`}>{fm(sm.source)}</th>
                <th className={`${cell} text-start`}>{fm(sm.journal)}</th>
                <th className={`${cell} text-start`}>
                  <span className="sr-only">{fm(cm.whyButton)}</span>
                </th>
              </tr>
            </thead>
            <tbody>
              <tr className="border-t border-border">
                <td className={`${cell} font-semibold`} colSpan={5}>
                  {fm(sm.opening)}
                </td>
                <td className={`${cell} text-end font-semibold`} data-running="">
                  {card.opening}
                </td>
                <td colSpan={5} />
              </tr>
              {card.results.map((row) => (
                <tr key={row.id} className="border-t border-border" data-movement={row.id}>
                  <td className={cell}>{row.date}</td>
                  <td className={cell}>
                    {row.cost_basis === "correction"
                      ? fm(cm.correctionRow)
                      : row.cost_basis === "landed_cost"
                        ? fm(cm.landedRow)
                        : row.reversal_of
                          ? fm(sm.reversal, { type: row.type_label })
                          : row.type_label}
                  </td>
                  <td className={cell}>{row.location.name}</td>
                  <td className={`${cell} text-end`}>{row.qty_in}</td>
                  <td className={`${cell} text-end`}>{row.qty_out}</td>
                  <td className={`${cell} text-end font-semibold`} data-running="">
                    {row.running}
                  </td>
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
                      <span className="text-fg-muted">{fm(sm.noJournal)}</span>
                    )}
                  </td>
                  <td className={cell}>
                    {Number(row.total_cost) !== 0 ? (
                      <WhyThisCost org={org} movement={row.id} cost={row.unit_cost} />
                    ) : null}
                  </td>
                </tr>
              ))}
              <tr className="border-t border-border">
                <td className={`${cell} font-semibold`} colSpan={5}>
                  {fm(sm.closing)}
                </td>
                <td className={`${cell} text-end font-semibold`} data-running="">
                  {card.closing}
                </td>
                <td colSpan={5} />
              </tr>
            </tbody>
          </table>
        </div>
      ) : (
        <p role="status" className="text-sm text-fg-muted">
          {fm(sm.loading)}
        </p>
      )}
    </section>
  );
}

/** Details | Stock tabs of a tracked item (H-03-T12); Batches/Serials (H-06-T12); Bill of
 * materials (H-08-T08, tracked items only); Analytics (H-09-T10) when the organisation has
 * inventory analytics — on every item type. */
export function ItemTabs({
  org,
  item,
  current,
  tracking = false,
  stock = true,
  analytics = false,
}: Readonly<{
  org: string;
  item: string;
  current: "details" | "stock" | "tracking" | "bom" | "analytics";
  /** H-06-T12: the Batches/Serials tab of a batch- or serial-tracked item. */
  tracking?: boolean;
  /** The Stock tab: tracked items only. */
  stock?: boolean;
  /** H-09-T10: the Analytics tab (feature inventory.analytics.read). */
  analytics?: boolean;
}>) {
  const fm = useFormatMessage();
  const tab = (on: boolean) =>
    `border-b-2 px-3 py-2 text-sm ${on ? "border-border-strong font-semibold text-fg" : "border-transparent text-fg-muted"}`;
  return (
    <nav aria-label={fm(sm.tabs)} className="flex gap-2 border-b border-border">
      <Link
        href={`/o/${org}/inventory/items/${item}`}
        className={tab(current === "details")}
        aria-current={current === "details" ? "page" : undefined}
      >
        {fm(sm.tabDetails)}
      </Link>
      {stock ? (
        <Link
          href={`/o/${org}/inventory/items/${item}/stock`}
          className={tab(current === "stock")}
          aria-current={current === "stock" ? "page" : undefined}
        >
          {fm(sm.tabStock)}
        </Link>
      ) : null}
      {tracking ? (
        <Link
          href={`/o/${org}/inventory/items/${item}/tracking`}
          className={tab(current === "tracking")}
          aria-current={current === "tracking" ? "page" : undefined}
        >
          {fm(tm.tab)}
        </Link>
      ) : null}
      {stock ? (
        <Link
          href={`/o/${org}/inventory/items/${item}/bom`}
          className={tab(current === "bom")}
          aria-current={current === "bom" ? "page" : undefined}
        >
          {fm(am.tab)}
        </Link>
      ) : null}
      {analytics || current === "analytics" ? (
        <Link
          href={`/o/${org}/inventory/items/${item}/analytics`}
          className={tab(current === "analytics")}
          aria-current={current === "analytics" ? "page" : undefined}
        >
          {fm(aim.tab)}
        </Link>
      ) : null}
    </nav>
  );
}
