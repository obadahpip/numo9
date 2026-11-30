"use client";

/**
 * Units on document lines (H-02-T13): the catalogue for the grid's Unit column and, per line,
 * what its item allows — each unit's conversion to the item's base unit ("1 box = 12 ea"),
 * the units with no path (listed, disabled), and the base quantity ("24 ea"). A line that picks
 * an item starts in the item's sales or purchase unit (else its base unit). The figures here are
 * the editor's preview; the server's line hook (H-02-T08) computes what is stored.
 */
import type { DocumentGridLine, DocumentLineUnits, PickerUnit } from "@numo9/ui";
import { formatQuantity } from "@numo9/ui";
import { useEffect, useMemo, useState } from "react";

import { useFormatMessage } from "@/i18n";

import { itemsApi, unitsApi, type Conversion, type Item } from "./api";
import { pickerUnit } from "./ItemUnitsSection";
import { um } from "./unitMessages";

interface ItemUnits {
  base: string | null;
  sales: string | null;
  purchase: string | null;
  conversions: Conversion[];
}

/**
 * How many base units one of each unit holds, for an item: breadth-first from the base unit
 * over the item's conversions and the global ones (both ways); the item's own factor for a pair
 * wins over a global one, as on the server.
 */
export function baseRatios(base: string, conversions: readonly Conversion[]): Map<string, number> {
  const itemPairs = new Set(
    conversions
      .filter((c) => c.scope === "item")
      .map((c) => [c.from_unit.id, c.to_unit.id].sort().join("|")),
  );
  const edges = new Map<string, { to: string; ratio: number }[]>();
  const add = (from: string, to: string, ratio: number) =>
    edges.set(from, [...(edges.get(from) ?? []), { to, ratio }]);
  for (const c of conversions) {
    const pair = [c.from_unit.id, c.to_unit.id].sort().join("|");
    if (c.scope === "global" && itemPairs.has(pair)) continue;
    const factor = Number(c.factor);
    if (!(factor > 0)) continue;
    // 1 from = factor to: one "to" holds 1/factor "from".
    add(c.from_unit.id, c.to_unit.id, factor);
    add(c.to_unit.id, c.from_unit.id, 1 / factor);
  }
  // ratio[u] = base units in one u; walk from the base: ratio[next] = ratio[current] / edge.
  const ratios = new Map<string, number>([[base, 1]]);
  const queue = [base];
  while (queue.length) {
    const current = queue.shift()!;
    for (const edge of edges.get(current) ?? []) {
      if (ratios.has(edge.to)) continue;
      ratios.set(edge.to, ratios.get(current)! / edge.ratio);
      queue.push(edge.to);
    }
  }
  return ratios;
}

export interface LineUnits {
  units: PickerUnit[] | undefined;
  lineUnits: Record<string, DocumentLineUnits>;
  labels: {
    unit: string;
    baseQty: string;
    noConversion: string;
    unknownUnit: (unit: string) => string;
  };
}

export function useLineUnits({
  org,
  side,
  lines,
  setLines,
}: {
  org: string;
  side: "sales" | "purchase";
  lines: readonly DocumentGridLine[];
  setLines: (update: (current: DocumentGridLine[]) => DocumentGridLine[]) => void;
}): LineUnits {
  const fm = useFormatMessage();
  const [units, setUnits] = useState<PickerUnit[] | undefined>(undefined);
  const [items, setItems] = useState<Record<string, ItemUnits>>({});

  useEffect(() => {
    let cancelled = false;
    void unitsApi
      .list(org)
      .then((r) => !cancelled && r.status === 200 && setUnits(r.body.results.map(pickerUnit)))
      .catch(() => undefined);
    return () => {
      cancelled = true;
    };
  }, [org]);

  const wanted = useMemo(
    () => [...new Set(lines.map((l) => l.item).filter(Boolean))].sort().join(","),
    [lines],
  );
  useEffect(() => {
    for (const id of wanted.split(",").filter(Boolean)) {
      if (items[id]) continue;
      void Promise.all([itemsApi.get(org, id), unitsApi.conversions(org, id)])
        .then(([item, conversions]) => {
          if (item.status !== 200) return;
          const body = item.body as Item;
          setItems((all) => ({
            ...all,
            [id]: {
              base: body.base_unit?.id ?? null,
              sales: body.sales_unit?.id ?? null,
              purchase: body.purchase_unit?.id ?? null,
              conversions: conversions.status === 200 ? conversions.body.results : [],
            },
          }));
        })
        .catch(() => undefined);
    }
  }, [org, wanted, items]);

  // A line with an item and no unit starts in the item's unit for this side.
  useEffect(() => {
    const missing = lines.some((l) => l.item && !l.unit && items[l.item]);
    if (!missing) return;
    setLines((current) =>
      current.map((line) => {
        const info = line.item ? items[line.item] : undefined;
        if (!info || line.unit) return line;
        const unit = (side === "sales" ? info.sales : info.purchase) ?? info.base;
        return unit ? { ...line, unit } : line;
      }),
    );
  }, [lines, items, side, setLines]);

  const lineUnits = useMemo(() => {
    const out: Record<string, DocumentLineUnits> = {};
    if (!units) return out;
    const byId = new Map(units.map((u) => [u.id, u]));
    for (const line of lines) {
      const info = line.item ? items[line.item] : undefined;
      if (!info?.base) continue;
      const base = byId.get(info.base);
      if (!base) continue;
      const ratios = baseRatios(info.base, info.conversions);
      const notes: Record<string, string> = { [base.id]: fm(um.baseUnitNote) };
      for (const [id, ratio] of ratios) {
        const unit = byId.get(id);
        if (unit && id !== base.id)
          notes[id] = fm(um.conversionNote, {
            from: unit.code,
            factor: formatQuantity(ratio),
            to: base.code,
          });
      }
      const ratio = line.unit ? ratios.get(line.unit) : 1;
      const qty = Number(line.quantity);
      out[line.id] = {
        notes,
        unavailable: units.filter((u) => !ratios.has(u.id)).map((u) => u.id),
        baseQty:
          ratio !== undefined && Number.isFinite(qty)
            ? `${formatQuantity(qty * ratio)} ${base.code}`
            : "",
      };
    }
    return out;
  }, [units, lines, items, fm]);

  const labels = useMemo(
    () => ({
      unit: fm(um.unitColumn),
      baseQty: fm(um.baseQtyColumn),
      noConversion: fm(um.noConversion),
      unknownUnit: (unit: string) => fm(um.unknownUnit, { unit }),
    }),
    [fm],
  );
  return { units, lineUnits, labels };
}
