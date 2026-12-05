import { drillHref, drillTarget, isLedgerCell, ledgerFormula, presetRange } from "./ledger";

/** L-02-T07 / T08 / T09 — the formulas the dialog writes, presets, drill targets, ledger cells. */
describe("ledger helpers (L-02)", () => {
  const today = new Date(2026, 11, 5);

  it("date presets are calendar months and years", () => {
    expect(presetRange("this_month", today)).toEqual({ from: "2026-12-01", to: "2026-12-31" });
    expect(presetRange("last_month", today)).toEqual({ from: "2026-11-01", to: "2026-11-30" });
    expect(presetRange("this_year", today)).toEqual({ from: "2026-01-01", to: "2026-12-31" });
    expect(presetRange("last_year", today)).toEqual({ from: "2025-01-01", to: "2025-12-31" });
    expect(presetRange("last_month", new Date(2026, 0, 15))).toEqual({
      from: "2025-12-01",
      to: "2025-12-31",
    });
    expect(presetRange("custom", today)).toBeNull();
  });

  it("builds GL, GLBAL and TB formulas; the accounting book is the default", () => {
    const base = { from: "2026-01-01", to: "2026-12-31", book: "accounting" as const };
    expect(ledgerFormula({ ...base, kind: "movement", code: "5000" })).toBe(
      '=GL("5000","2026-01-01","2026-12-31")',
    );
    expect(ledgerFormula({ ...base, kind: "movement", code: "5000", book: "tax" })).toBe(
      '=GL("5000","2026-01-01","2026-12-31","tax")',
    );
    expect(ledgerFormula({ ...base, kind: "balance", code: "1000", book: "both" })).toBe(
      '=GLBAL("1000","2026-12-31","both")',
    );
    expect(ledgerFormula({ ...base, kind: "range", low: " 5000", high: "5999 " })).toBe(
      '=TB("5000:5999","2026-12-31")',
    );
    expect(ledgerFormula({ ...base, kind: "movement" })).toBeNull();
    expect(
      ledgerFormula({ ...base, kind: "movement", code: "5000", from: "2027-01-01" }),
    ).toBeNull();
    expect(ledgerFormula({ ...base, kind: "range", low: "5000" })).toBeNull();
    expect(ledgerFormula({ ...base, kind: "balance", code: "1000", to: "" })).toBeNull();
  });

  it("knows which cells read the ledger", () => {
    expect(isLedgerCell({ f: '=GL("5000",1,2)' })).toBe(true);
    expect(isLedgerCell({ f: '=ROUND(gltax("qst",1,2),0)*2' })).toBe(true);
    expect(isLedgerCell({ f: "=SUM(A1:A3)" })).toBe(false);
    expect(isLedgerCell({ f: "=GL(" })).toBe(false);
    expect(isLedgerCell("GL")).toBe(false);
  });

  it("drills a single GL / GLBAL / TB call to Account transactions", () => {
    expect(drillTarget({ f: '=GL("5000","2026-01-01","2026-12-31","tax")' })).toEqual({
      account: "5000",
      from: "2026-01-01",
      to: "2026-12-31",
      book: "tax",
    });
    expect(drillTarget({ f: '=GLBAL("1000",46387)' })).toEqual({
      account: "1000",
      to: "2026-12-31",
      book: "accounting",
    });
    expect(drillTarget({ f: '=GL("5000:5999",1,2)' })).toBeNull();
    expect(drillTarget({ f: "=GL(A1,1,2)" })).toBeNull();
    expect(drillTarget({ f: '=GL("5000",1,2)*2' })).toBeNull();
    expect(drillTarget({ f: '=GL("5000","2026-01-01","2026-12-31","cash")' })).toBeNull();
    expect(
      drillHref("acme", { account: "5000", from: "2026-01-01", to: "2026-12-31", book: "tax" }),
    ).toBe(
      "/o/acme/reports/account_transactions?account=5000&date_to=2026-12-31&date_from=2026-01-01&book=tax",
    );
    expect(drillHref("acme", { account: "1000", to: "2026-12-31", book: "both" })).toContain(
      "date_from=1900-01-01&book=accounting",
    );
  });
});
