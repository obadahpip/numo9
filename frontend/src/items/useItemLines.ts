"use client";

/**
 * Items on document lines (H-01-T20): the catalog for the grid's item picker and what picking
 * an item does — one request to the price resolver (H-01-T12) fills the line's description,
 * account and price (customer price → the customer's list → the default list → base price;
 * purchase lines take the base cost), the price's source is shown under the item, and tracked
 * stock says its quantities move stock once approved (services and untracked goods say nothing
 * about stock). The tax code then follows the item through the tax resolver (G-02).
 */
import type { DocumentGridLine, PickerItem } from "@numo9/ui";
import { useCallback, useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { itemsApi } from "./api";
import { ilnm } from "./lineMessages";

export interface ItemLinesInput {
  org: string;
  side: "sales" | "purchase";
  /** The customer or supplier (customer prices and lists). */
  contact: string | null;
  date: string;
  currency?: string;
  setLines: (update: (current: DocumentGridLine[]) => DocumentGridLine[]) => void;
}

export interface ItemLines {
  items: PickerItem[];
  onItemPick: (lineId: string, item: PickerItem | null) => void;
  itemHints: Record<string, string>;
  itemTypes: Record<PickerItem["type"], string>;
  noItems: string;
}

export function useItemLines({
  org,
  side,
  contact,
  date,
  currency,
  setLines,
}: ItemLinesInput): ItemLines {
  const fm = useFormatMessage();
  const [items, setItems] = useState<PickerItem[]>([]);
  const [itemHints, setHints] = useState<Record<string, string>>({});

  useEffect(() => {
    let cancelled = false;
    void itemsApi
      .list(org, side === "sales" ? { sold: true, limit: 200 } : { purchased: true, limit: 200 })
      .then((r) => {
        if (cancelled) return;
        setItems(
          r.status === 200 && Array.isArray(r.body?.results)
            ? r.body.results.map((i) => ({
                id: i.id,
                code: i.code,
                name: i.name,
                type: i.type,
                sku: i.sku,
                barcode: i.barcode,
              }))
            : [],
        );
      })
      .catch(() => !cancelled && setItems([]));
    return () => {
      cancelled = true;
    };
  }, [org, side]);

  const onItemPick = useCallback(
    (lineId: string, item: PickerItem | null) => {
      if (!item) {
        setHints((all) => {
          const rest = { ...all };
          delete rest[lineId];
          return rest;
        });
        return;
      }
      void itemsApi
        .resolve(org, { item: item.id, side, contact, date, currency })
        .then((r) => {
          if (r.status !== 200 || !r.body?.item) return;
          const answer = r.body;
          const price = answer.price.price;
          setLines((current) =>
            current.map((line) =>
              line.id !== lineId
                ? line
                : {
                    ...line,
                    item: item.id,
                    // H-02-T13: the new item's sales / purchase unit applies (useLineUnits).
                    unit: line.item === item.id ? line.unit : null,
                    description: answer.description || line.description,
                    account: answer.account?.id ?? line.account,
                    unitPrice: price !== null ? Number(price).toFixed(2) : line.unitPrice,
                  },
            ),
          );
          const notes = [
            answer.item.is_tracked ? fm(ilnm.stockHint) : "",
            answer.price.label ? fm(ilnm.priceSource, { source: answer.price.label }) : "",
          ].filter(Boolean);
          setHints((all) => ({ ...all, [lineId]: notes.join(" · ") }));
        })
        .catch(() => undefined);
    },
    [org, side, contact, date, currency, setLines, fm],
  );

  const itemTypes = useMemo(
    () => ({ tracked: fm(ilnm.tracked), untracked: fm(ilnm.untracked), service: fm(ilnm.service) }),
    [fm],
  );
  return { items, onItemPick, itemHints, itemTypes, noItems: fm(ilnm.noItems) };
}
