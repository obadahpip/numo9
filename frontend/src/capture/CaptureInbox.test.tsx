import { describe, expect, it } from "vitest";

import { allHigh } from "./fields";
import { captureRow } from "./fixtures";

describe("batch mode rule (E-05-T17)", () => {
  it("takes only read items whose every field is High", () => {
    expect(allHigh(captureRow(1))).toBe(true);
    expect(allHigh(captureRow(2, { band: "medium" }))).toBe(false);
    expect(allHigh(captureRow(3, { status: "failed" }))).toBe(false);
  });
});
