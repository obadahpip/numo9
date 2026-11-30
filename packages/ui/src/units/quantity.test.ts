import { describe, expect, it } from "vitest";

import fixtures from "../../../../backend/tests/fixtures/items/quantity_parser.json";
import { formatQuantity, parseQuantity, type PickerUnit } from "./quantity";

/** H-02-T06/T13: the grid parses quantities exactly as the server (shared fixtures). */
const units: PickerUnit[] = fixtures.units.map((u) => ({
  id: `u-${u.code}`,
  code: u.code,
  name: u.name,
  dimension: u.dimension as PickerUnit["dimension"],
  aliases: u.aliases,
}));

const ERRORS: Record<string, string> = {
  "inventory.quantity.invalid": "invalid",
  "inventory.quantity.unknown_unit": "unknown_unit",
};

describe("quantity parser mirror (H-02-T13)", () => {
  it.each(fixtures.cases)("$input", (fixture) => {
    const parsed = parseQuantity(fixture.input, units);
    if ("error" in fixture && fixture.error) {
      expect(parsed.ok).toBe(false);
      if (!parsed.ok) expect(parsed.error).toBe(ERRORS[fixture.error]);
      return;
    }
    expect(parsed.ok).toBe(true);
    if (!parsed.ok) return;
    expect(Number(parsed.quantity)).toBe(Number(fixture.quantity));
    expect(parsed.unit?.code ?? null).toBe(fixture.unit);
  });

  it("keeps the unit as typed and reports an unknown one", () => {
    const parsed = parseQuantity("2 crate", units);
    expect(parsed).toEqual({ ok: false, error: "unknown_unit", typed: "crate" });
    const box = parseQuantity("2bx", units);
    expect(box.ok && box.typed).toBe("bx");
  });

  it("formats quantities without trailing zeros", () => {
    expect(formatQuantity("24.000000")).toBe("24");
    expect(formatQuantity("0.0833")).toBe("0.0833");
  });
});
