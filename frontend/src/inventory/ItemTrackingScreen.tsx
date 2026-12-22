"use client";

/**
 * The item's Batches/Serials tab (H-06-T12, wireframe H-06.1 marker 6),
 * `/o/:org/inventory/items/:id/tracking`: a batch item lists each batch × location with its
 * manufacture date, expiry chip (amber ≤ 30 days, red expired) and quantity; a serial item lists
 * its serial numbers with status, location and last movement. "In stock only" (on by default)
 * hides batches without stock and serials issued or scrapped. Every row links to the
 * traceability report.
 */
import { Badge } from "@numo9/ui";
import Link from "next/link";
import { useEffect, useState } from "react";

import { useFeatureAllowed } from "@/catalogue/Gated";
import { useFormatMessage } from "@/i18n";
import { itemsApi, type Item } from "@/items/api";
import { iem } from "@/items/editorMessages";

import { ExpiryChip, todayIso } from "./ExpiryChip";
import { ItemTabs } from "./StockCard";
import { trackingApi, type BatchRow, type SerialRow, type SerialStatus } from "./trackingApi";
import { tm } from "./trackingMessages";

export function serialStatusLabel(
  fm: ReturnType<typeof useFormatMessage>,
  status: SerialStatus,
): string {
  return fm(
    status === "in_stock"
      ? tm.statusInStock
      : status === "issued"
        ? tm.statusIssued
        : tm.statusScrapped,
  );
}

export function ItemTrackingScreen({
  org,
  id,
  today = todayIso(),
}: Readonly<{ org: string; id: string; today?: string }>) {
  const fm = useFormatMessage();
  const analytics = useFeatureAllowed("inventory.analytics.read"); // H-09-T10
  const [item, setItem] = useState<Item | null>(null);
  const [inStock, setInStock] = useState(true);
  const [batches, setBatches] = useState<BatchRow[] | null>(null);
  const [serials, setSerials] = useState<SerialRow[] | null>(null);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    void itemsApi.get(org, id).then((r) => {
      if (r.status === 200) setItem(r.body);
      else setFailed(true);
    });
  }, [org, id]);

  const mode = item?.tracking_mode ?? "none";
  useEffect(() => {
    if (mode === "batch")
      void trackingApi.batches(org, { item: id, in_stock: inStock, limit: 500 }).then((r) => {
        if (r.status === 200) setBatches(r.body.results);
        else setFailed(true);
      });
    if (mode === "serial")
      void trackingApi
        .serials(org, { item: id, status: inStock ? "in_stock" : undefined, limit: 500 })
        .then((r) => {
          if (r.status === 200) setSerials(r.body.results);
          else setFailed(true);
        });
  }, [org, id, mode, inStock]);

  const cell = "px-3 py-2";
  const head = `${cell} text-start font-semibold`;
  const trace = (kind: "batch" | "serial", rowId: string, number: string) => (
    <Link href={`/o/${org}/inventory/trace?${kind}=${rowId}`} className="text-fg-link underline">
      {fm(tm.traceLink, { number })}
    </Link>
  );

  return (
    <div className="flex max-w-6xl flex-col gap-4" data-item-tracking="">
      <h1 className="text-2xl font-semibold tracking-tight text-fg">
        {item ? fm(iem.title, { code: item.code, name: item.name }) : null}
      </h1>
      <ItemTabs org={org} item={id} current="tracking" tracking analytics={analytics} />
      {failed ? (
        <p role="alert" className="text-sm text-fg-danger">
          {fm(tm.loadFailed)}
        </p>
      ) : null}
      {item && mode === "none" ? (
        <p className="text-sm text-fg-muted">{fm(tm.notTrackedItem)}</p>
      ) : null}
      {mode !== "none" ? (
        <div className="flex flex-wrap items-center gap-4">
          <h2 className="text-lg font-semibold text-fg">
            {fm(mode === "batch" ? tm.tabTitleBatches : tm.tabTitleSerials)}
          </h2>
          <label className="flex items-center gap-2 text-sm text-fg">
            <input
              type="checkbox"
              checked={inStock}
              onChange={(e) => setInStock(e.target.checked)}
            />
            {fm(tm.inStockOnly)}
          </label>
        </div>
      ) : null}
      {mode === "batch" && batches ? (
        batches.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(tm.emptyBatches)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm text-fg" data-batch-table="">
              <thead className="bg-surface-muted">
                <tr>
                  <th className={head}>{fm(tm.batchNumber)}</th>
                  <th className={head}>{fm(tm.mfgDate)}</th>
                  <th className={head}>{fm(tm.expiryDate)}</th>
                  <th className={head}>{fm(tm.location)}</th>
                  <th className={`${cell} text-end font-semibold`}>{fm(tm.onHand)}</th>
                  <th className={head}>
                    <span className="sr-only">{fm(tm.traceTitle)}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {batches.flatMap((batch) =>
                  (batch.levels.length ? batch.levels : [null]).map((level) => (
                    <tr
                      key={`${batch.id}-${level?.location.id ?? "none"}`}
                      className="border-t border-border"
                    >
                      <td className={`${cell} font-mono`}>{batch.number}</td>
                      <td className={cell}>{batch.mfg_date ?? ""}</td>
                      <td className={cell}>
                        <ExpiryChip
                          date={batch.expiry_date}
                          state={batch.expiry_state}
                          today={today}
                        />
                      </td>
                      <td className={cell}>{level?.location.name ?? fm(tm.notTracked)}</td>
                      <td className={`${cell} text-end`}>{level ? level.qty : batch.on_hand}</td>
                      <td className={cell}>{trace("batch", batch.id, batch.number)}</td>
                    </tr>
                  )),
                )}
              </tbody>
            </table>
          </div>
        )
      ) : null}
      {mode === "serial" && serials ? (
        serials.length === 0 ? (
          <p className="text-sm text-fg-muted">{fm(tm.emptySerials)}</p>
        ) : (
          <div className="relative overflow-x-auto" data-table-scroll="">
            <table className="w-full text-sm text-fg" data-serial-table="">
              <thead className="bg-surface-muted">
                <tr>
                  <th className={head}>{fm(tm.serialNumber)}</th>
                  <th className={head}>{fm(tm.status)}</th>
                  <th className={head}>{fm(tm.location)}</th>
                  <th className={head}>{fm(tm.lastMoved)}</th>
                  <th className={head}>
                    <span className="sr-only">{fm(tm.traceTitle)}</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {serials.map((serial) => (
                  <tr key={serial.id} className="border-t border-border">
                    <td className={`${cell} font-mono`}>{serial.number}</td>
                    <td className={cell}>
                      <Badge tone={serial.status === "in_stock" ? "success" : "neutral"}>
                        {serialStatusLabel(fm, serial.status)}
                      </Badge>
                    </td>
                    <td className={cell}>{serial.location?.name ?? fm(tm.notTracked)}</td>
                    <td className={cell}>{serial.last_movement?.date ?? ""}</td>
                    <td className={cell}>{trace("serial", serial.id, serial.number)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )
      ) : null}
    </div>
  );
}
