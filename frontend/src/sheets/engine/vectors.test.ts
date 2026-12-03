/**
 * L-01-T04 / T05 — the browser formula engine on the shared test vectors. The same file is read by
 * backend/tests/test_sheets_formula_vectors.py: ≥ 300 vectors, identical results on both sides.
 */
import VECTORS from "../../../../backend/tests/fixtures/sheets/formula_vectors.json";
import { recalculate, splitKey, toJson, type Cells, type JsonValue } from "./index";

interface Vector {
  id: string;
  group: string;
  fixture?: string;
  sheets?: Record<string, Cells>;
  formula?: string;
  at?: string;
  expect?: JsonValue;
  expect_cells?: Record<string, JsonValue>;
}

const data = VECTORS as unknown as {
  default_at: string;
  fixtures: Record<string, Record<string, Cells>>;
  vectors: Vector[];
};

function run(vector: Vector): [Record<string, JsonValue>, Record<string, JsonValue>] {
  const sheets: Record<string, Cells> = structuredClone(
    vector.fixture ? data.fixtures[vector.fixture]! : (vector.sheets ?? { Sheet1: {} }),
  );
  let wanted: Record<string, JsonValue>;
  if (vector.formula !== undefined) {
    const at = vector.at ?? data.default_at;
    const [tab, where] = splitKey(at);
    sheets[tab]![where] = { f: vector.formula };
    wanted = { [at]: vector.expect! };
  } else wanted = vector.expect_cells!;
  const values = recalculate(sheets);
  const found: Record<string, JsonValue> = {};
  for (const key of Object.keys(wanted)) found[key] = toJson(values.get(key)!);
  return [found, wanted];
}

describe("formula vectors (shared with the server engine)", () => {
  it("has at least 300 vectors with unique ids", () => {
    const ids = data.vectors.map((v) => v.id);
    expect(ids.length).toBeGreaterThanOrEqual(300);
    expect(new Set(ids).size).toBe(ids.length);
  });

  it.each(data.vectors.map((v) => [v.id, v] as const))("%s", (_id, vector) => {
    const [found, wanted] = run(vector);
    for (const [key, value] of Object.entries(wanted)) {
      expect({ cell: key, formula: vector.formula, value: found[key] }).toEqual({
        cell: key,
        formula: vector.formula,
        value,
      });
    }
  });
});
