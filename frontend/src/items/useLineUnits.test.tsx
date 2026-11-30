import { act, renderHook, waitFor } from "@testing-library/react";
import { newDocumentLine, type DocumentGridLine } from "@numo9/ui";
import { useState } from "react";
import { vi } from "vitest";

import { IntlWrapper } from "@/test/intl";

import type { Conversion } from "./api";
import { CHAIR, ORG, UNITS, item, serveJson } from "./fixtures";
import { baseRatios, useLineUnits } from "./useLineUnits";

/**
 * H-02-T13 — the grid's units for a line's item: conversions to the base unit (item first, then
 * global, chains followed), units without a path, the base quantity, and the item's default unit.
 */
afterEach(() => vi.unstubAllGlobals());

const ref = (code: string) => ({ id: `unit-${code}`, code, name: code });
const conv = (from: string, to: string, factor: string, scope: "item" | "global"): Conversion => ({
  id: `${from}-${to}-${scope}`,
  item: scope === "item" ? { id: CHAIR, code: "CH-100", name: "Chair" } : null,
  scope,
  from_unit: ref(from),
  to_unit: ref(to),
  factor,
  label: `1 ${from} = ${factor} ${to}`,
});

test("base ratios follow chains both ways and prefer the item's factor", () => {
  const ratios = baseRatios("unit-ea", [
    conv("box", "ea", "12", "item"),
    conv("case", "box", "2", "item"),
    conv("dz", "ea", "13", "item"),
    conv("dz", "ea", "12", "global"),
  ]);
  expect(ratios.get("unit-box")).toBe(12);
  expect(ratios.get("unit-case")).toBe(24);
  expect(ratios.get("unit-dz")).toBe(13);
  expect(ratios.has("unit-kg")).toBe(false);
});

test("a line of the item gets its purchase unit, notes and base quantity", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn(
      serveJson((raw) => {
        const url = new URL(raw, "http://x");
        if (url.pathname.endsWith("/inventory/units")) return { body: { results: UNITS } };
        if (url.pathname.endsWith("/conversions"))
          return {
            body: { results: [conv("box", "ea", "12", "item"), conv("case", "box", "2", "item")] },
          };
        if (url.pathname.endsWith(`/items/${CHAIR}`))
          return {
            body: item({ base_unit: ref("ea"), purchase_unit: ref("box"), sales_unit: null }),
          };
        return { body: { results: [] } };
      }),
    ),
  );
  const { result } = renderHook(
    () => {
      const [lines, setLines] = useState<DocumentGridLine[]>([
        { ...newDocumentLine(), id: "l1", item: CHAIR, quantity: "2" },
      ]);
      return {
        lines,
        setLines,
        units: useLineUnits({ org: ORG, side: "purchase", lines, setLines }),
      };
    },
    { wrapper: IntlWrapper },
  );
  await waitFor(() => expect(result.current.lines[0]?.unit).toBe("unit-box"));
  await waitFor(() => expect(result.current.units.lineUnits.l1?.baseQty).toBe("24 ea"));
  const info = result.current.units.lineUnits.l1!;
  expect(info.notes?.["unit-box"]).toBe("1 box = 12 ea");
  expect(info.notes?.["unit-case"]).toBe("1 case = 24 ea");
  expect(info.notes?.["unit-ea"]).toBe("base unit");
  expect(info.unavailable).toContain("unit-kg");
  act(() =>
    result.current.setLines((c) => c.map((l) => ({ ...l, unit: "unit-case", quantity: "1" }))),
  );
  await waitFor(() => expect(result.current.units.lineUnits.l1?.baseQty).toBe("24 ea"));
  expect(result.current.units.labels.unknownUnit("crate")).toContain("crate");
});
