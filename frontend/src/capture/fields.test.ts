import { describe, expect, it } from "vitest";

import { formRows, tabOrder } from "./fields";
import { captureFields, captureItem } from "./fixtures";

describe("capture form fields (E-05-T16)", () => {
  it("orders the keyboard by lowest confidence first, then the form's layout", () => {
    const order = tabOrder(formRows(captureItem(1))).map((row) => row.name);
    expect(order).toEqual([
      "invoice_number", // Low 0.41
      "hst", // Medium 0.74
      "account", // Medium 0.80
      "currency", // High 0.90
      "date", // High 0.95, then by position
      "subtotal",
      "tax_total",
      "total",
      "tax_code",
      "supplier",
      "supplier_name",
    ]);
  });

  it("puts fields nothing was read for first, as Low with a score of 0", () => {
    const item = captureItem(1, { fields: captureFields().filter((f) => f.name !== "date") });
    const rows = tabOrder(formRows(item));
    expect(rows[0]).toMatchObject({ name: "date", band: "low", score: 0, field: null });
  });

  it("shows a tax amount only when one was read", () => {
    const names = formRows(captureItem(1)).map((row) => row.name);
    expect(names).toContain("hst");
    expect(names).not.toContain("gst");
    expect(names).not.toContain("qst");
  });
});
